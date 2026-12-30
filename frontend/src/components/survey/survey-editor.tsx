"use client";

import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";
import { LANGUAGE_NAMES, routing } from "@/i18n/routing";
import { ApiError, apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import {
  copyQuestion,
  languageFor,
  moved,
  moveQuestion,
  newQuestion,
  newSection,
  newTestQuestion,
  type Answers,
  type Content,
  type Language,
  type Problem,
  type Question,
  type QuestionsImported,
  type Section,
  type Survey,
  type SurveySettings,
  type TestRules,
  splitMarking,
  type Version,
  withMarking,
} from "@/lib/survey";
import { Link } from "@/i18n/navigation";
import { useLeaveWarning } from "@/lib/use-leave-warning";
import { Dialog } from "../dialog";
import { ErrorMessage, Form, useAction } from "../form";
import { ImportDialog } from "./import-dialog";
import { QuestionEditor, type QuestionAction } from "./question-editor";
import { SettingsFields } from "./settings-fields";
import { TestRulesFields } from "./test-rules-fields";
import { ProblemsDialog } from "./problems-dialog";
import { LanguageChoice, SurveyForm } from "./survey-form";
import { TextFields } from "./text-fields";
import { Message } from "@/components/message";
import { clearToast, toast } from "@/components/toasts";

type Props = { initial: Survey; reload: () => void };
type Confirm =
  | { kind: "publish" }
  | { kind: "import" }
  | { kind: "problems" }
  | { kind: "section"; section: Section };

export function SurveyEditor({ initial, reload }: Props) {
  const t = useTranslations();
  const locale = useLocale();
  const [saved, setSaved] = useState(initial);
  const [settings, setSettings] = useState<SurveySettings>(initial);
  const [content, setContent] = useState(() => withMarking(initial));
  const [rules, setRules] = useState<TestRules>(initial.marking);
  const isTest = saved.assessment_type === "TEST";
  const [dirty, setDirty] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const [preview, setPreview] = useState<Content | null>(null);
  const place = useRef(0); // how far down the editor was before the preview
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [problems, setProblems] = useState<Problem[]>([]);
  const { busy, error, run } = useAction();
  const archived = saved.status === "ARCHIVED";

  // Where the editor goes once the pop-up has closed and a new question is on the page.
  const [target, setTarget] = useState<{ id: string } | null>(null);

  useLeaveWarning(dirty);

  useEffect(() => {
    if (target) showPlace(target.id);
  }, [target]);

  useEffect(() => {
    if (!preview && place.current) window.scrollTo(0, place.current);
  }, [preview]);

  const edit = useCallback((change: (content: Content) => Content) => {
    setContent(change);
    setDirty(true);
  }, []);

  const changeSection = (section: Section) =>
    edit((c) => ({ ...c, sections: c.sections.map((s) => (s.id === section.id ? section : s)) }));

  const changeQuestion = useCallback(
    (question: Question) =>
      edit((c) => ({
        ...c,
        sections: c.sections.map((s) =>
          s.questions.some((q) => q.id === question.id)
            ? { ...s, questions: s.questions.map((q) => (q.id === question.id ? question : q)) }
            : s,
        ),
      })),
    [edit],
  );

  const act = useCallback(
    (id: string, action: QuestionAction) => {
      if (action === "open" || action === "close") {
        setOpenId(action === "open" ? id : null);
      } else if (action === "up" || action === "down") {
        const step = action === "up" ? -1 : 1;
        edit((c) => ({ ...c, sections: moveQuestion(c.sections, id, step) }));
      } else {
        edit((c) => ({
          ...c,
          sections: c.sections.map((s) => ({
            ...s,
            questions: s.questions.flatMap((q) =>
              q.id !== id ? [q] : action === "copy" ? [q, copyQuestion(q)] : [],
            ),
          })),
        }));
      }
    },
    [edit],
  );

  function openPreview(shown: Content) {
    place.current = window.scrollY;
    setPreview(shown);
  }

  function addQuestion(section: Section) {
    const question = isTest ? newTestQuestion() : newQuestion();
    changeSection({ ...section, questions: [...section.questions, question] });
    setOpenId(question.id);
    return question.id;
  }

  /** Goes to where a problem is put right. A survey without questions gets its first one. */
  function fix(problem: Problem) {
    setConfirm(null);
    if (problem.code === "no_questions") {
      let [section] = content.sections;
      if (!section) {
        section = newSection();
        const added = section;
        edit((c) => ({ ...c, sections: [added] }));
      }
      setProblems((old) => old.filter((p) => p !== problem));
      setTarget({ id: addQuestion(section) });
      return;
    }
    if (problem.question_id) setOpenId(problem.question_id);
    setTarget({ id: problem.question_id ?? problem.section_id ?? SETTINGS });
  }

  function toggleLanguage(language: Language) {
    edit((c) => {
      const languages = routing.locales.filter((l) =>
        l === language ? !c.languages.includes(l) : c.languages.includes(l),
      );
      return languages.length ? { ...c, languages } : c;
    });
  }

  async function save(): Promise<Survey> {
    if (!dirty) return saved;
    const { code, kind, anonymity_mode, category_id } = settings;
    const { content: plain, points, correct } = splitMarking(content);
    const { partial_credit, review } = rules;
    const next = await apiFetch<Survey>(`/admin/surveys/${saved.id}`, {
      method: "PUT",
      body: {
        code,
        kind,
        anonymity_mode,
        category_id,
        content: plain,
        revision: saved.revision,
        marking: isTest ? { correct, partial_credit, review } : { points },
      },
    });
    setSaved(next);
    setDirty(false);
    setProblems((old) => (old.length ? next.problems : old)); // some may have been put right
    return next;
  }

  /** Asks only when the survey is ready, and otherwise says what is missing. */
  async function askToPublish() {
    clearToast();
    const { problems: found } = await save();
    setProblems(found);
    setConfirm({ kind: found.length ? "problems" : "publish" });
  }

  async function publish() {
    try {
      const { revision } = await save();
      const path = `/admin/surveys/${saved.id}/publish`;
      setSaved(await apiFetch<Survey>(path, { method: "POST", body: { revision } }));
      setProblems([]);
      toast("surveyPublished");
    } catch (caught) {
      if (!(caught instanceof ApiError) || caught.code !== "survey_incomplete") throw caught;
      setProblems(caught.details as Problem[]);
      setConfirm({ kind: "problems" });
    }
  }

  /** The questions go into the saved draft, so what is on the page is saved first. */
  async function askForFile() {
    clearToast();
    await save();
    setConfirm({ kind: "import" });
  }

  function imported({ survey, imported: count, skipped }: QuestionsImported) {
    const known = new Set(content.sections.flatMap((s) => s.questions.map((q) => q.id)));
    const added = survey.content.sections.flatMap((s) => s.questions);
    setConfirm(null);
    setSaved(survey);
    setContent(withMarking(survey));
    setProblems((old) => (old.length ? survey.problems : old));
    toast("questionsAdded", { count, skipped });
    const first = added.find((q) => !known.has(q.id));
    if (first) setTarget({ id: first.id });
  }

  const setArchived = (action: "archive" | "restore") =>
    run(async () => {
      setSaved(await apiFetch<Survey>(`/admin/surveys/${saved.id}/${action}`, { method: "POST" }));
      toast(action === "archive" ? "surveyArchived" : "surveyRestored");
    });

  if (preview) {
    return <Preview content={preview} isTest={isTest} onClose={() => setPreview(null)} />;
  }

  const starts = content.sections.map((_, index) =>
    content.sections.slice(0, index).reduce((sum, s) => sum + s.questions.length, 0),
  );
  const invalid = new Set(problems.map((problem) => problem.question_id));
  const conflict = error instanceof ApiError && error.code === "edit_conflict";

  return (
    <>
      <h1>{content.title[languageFor(content, locale)] || t("Surveys.untitled")}</h1>
      <div className="toolbar">
        <p role="status">
          {isTest && `${t("AssessmentType.TEST")} · `}
          {t(`SurveyStatus.${saved.status}`)}
          {!archived && ` · ${dirty ? t("Editor.unsaved") : t("Editor.saved")}`}
        </p>
        <div className="actions">
          {!archived && (
            <>
              <button
                type="button"
                disabled={busy || !dirty}
                onClick={() =>
                  run(async () => {
                    await save();
                    toast("surveySaved");
                  })
                }
              >
                {t("Editor.save")}
              </button>
              <button
                type="button"
                className="secondary"
                disabled={busy || (!dirty && !saved.has_unpublished_changes)}
                onClick={() => run(askToPublish)}
              >
                {t("Editor.publish")}
              </button>
            </>
          )}
          <button type="button" className="secondary" onClick={() => openPreview(content)}>
            {t("Editor.preview")}
          </button>
          <button
            type="button"
            className="secondary"
            disabled={busy || dirty}
            onClick={() => setArchived(archived ? "restore" : "archive")}
          >
            {archived ? t("Editor.restore") : t("Editor.archive")}
          </button>
          {saved.versions.length > 0 && !dirty && (
            <Link href={`/admin/surveys/${saved.id}/assignments`} className="button secondary">
              {t("Assign.title")}
            </Link>
          )}
        </div>
        <ErrorMessage error={error} />
        {conflict && (
          <button type="button" className="secondary" onClick={reload}>
            {t("Editor.reload")}
          </button>
        )}
        {problems.length > 0 && (
          <Message tone="warn">
            {t("Editor.unready")}{" "}
            <button
              type="button"
              className="secondary small"
              onClick={() => setConfirm({ kind: "problems" })}
            >
              {t("Editor.showProblems")}
            </button>
          </Message>
        )}
      </div>

      {archived && <Message tone="info">{t("Editor.archivedNote")}</Message>}
      {!archived && (
        <>
          <section className="panel" id={SETTINGS}>
            <h2>{t("Editor.settings")}</h2>
            <TextFields
              label={t("Surveys.name")}
              value={content.title}
              languages={content.languages}
              onChange={(title) => edit((c) => ({ ...c, title }))}
            />
            <TextFields
              label={t("Editor.description")}
              value={content.description}
              languages={content.languages}
              onChange={(description) => edit((c) => ({ ...c, description }))}
              multiline
              maxLength={5000}
            />
            <SettingsFields
              isTest={isTest}
              value={settings}
              onChange={(value) => {
                setSettings(value);
                setDirty(true);
              }}
            />
            {isTest && (
              <TestRulesFields
                value={rules}
                onChange={(value) => {
                  setRules(value);
                  setDirty(true);
                }}
              />
            )}
            <fieldset>
              <legend>{t("Editor.languages")}</legend>
              {routing.locales.map((language) => (
                <label className="checkbox" key={language}>
                  <input
                    type="checkbox"
                    checked={content.languages.includes(language)}
                    onChange={() => toggleLanguage(language)}
                  />
                  <span lang={language}>{LANGUAGE_NAMES[language]}</span>
                </label>
              ))}
            </fieldset>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={!!content.shuffle_options}
                onChange={(event) => {
                  const shuffle_options = event.currentTarget.checked;
                  edit((c) => ({ ...c, shuffle_options }));
                }}
              />
              <span>
                {t("Editor.shuffle")}
                <small>{t("Editor.shuffleHint")}</small>
              </span>
            </label>
          </section>
          {content.sections.map((section, index) => (
            <section className="panel" key={section.id} id={section.id}>
              <div className="question-head">
                <h2>{t("Editor.section", { number: index + 1 })}</h2>
                <div className="actions">
                  {([-1, 1] as const).map((step) => (
                    <button
                      key={step}
                      type="button"
                      className="secondary small"
                      aria-label={`${step < 0 ? t("Editor.up") : t("Editor.down")}: ${t("Editor.section", { number: index + 1 })}`}
                      disabled={!content.sections[index + step]}
                      onClick={() =>
                        edit((c) => ({ ...c, sections: moved(c.sections, index, step) }))
                      }
                    >
                      {step < 0 ? t("Editor.up") : t("Editor.down")}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="secondary small"
                    onClick={() => setConfirm({ kind: "section", section })}
                  >
                    {t("Editor.removeSection")}
                  </button>
                </div>
              </div>
              <TextFields
                label={t("Editor.sectionTitle")}
                value={section.title}
                languages={content.languages}
                onChange={(title) => changeSection({ ...section, title })}
              />
              <TextFields
                label={t("Editor.sectionDescription")}
                value={section.description}
                languages={content.languages}
                onChange={(description) => changeSection({ ...section, description })}
                multiline
                maxLength={5000}
              />
              <ol className="questions">
                {section.questions.map((question, position) => (
                  <QuestionEditor
                    key={question.id}
                    question={question}
                    number={(starts[index] ?? 0) + position + 1}
                    languages={content.languages}
                    open={openId === question.id}
                    invalid={invalid.has(question.id)}
                    shuffled={!!content.shuffle_options}
                    isTest={isTest}
                    onChange={changeQuestion}
                    onAction={act}
                  />
                ))}
              </ol>
              <button type="button" className="secondary" onClick={() => addQuestion(section)}>
                {t("Editor.addQuestion")}
              </button>
            </section>
          ))}
          <button
            type="button"
            className="secondary"
            onClick={() => edit((c) => ({ ...c, sections: [...c.sections, newSection()] }))}
          >
            {t("Editor.addSection")}
          </button>{" "}
          <button
            type="button"
            className="secondary"
            disabled={busy}
            onClick={() => run(askForFile)}
          >
            {t("Editor.importQuestions")}
          </button>
        </>
      )}

      {saved.versions.length > 0 && (
        <section className="status">
          <h2>{t("Editor.versions")}</h2>
          <ul>
            {saved.versions.map(({ version_number: number, created_at }) => (
              <li key={number}>
                <button
                  type="button"
                  className="secondary small"
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      const path = `/admin/surveys/${saved.id}/versions/${number}`;
                      openPreview((await apiFetch<Version>(path)).content);
                    })
                  }
                >
                  {t("Surveys.version", { number })}
                </button>{" "}
                {formatDateTime(created_at)}
              </li>
            ))}
          </ul>
        </section>
      )}

      {confirm?.kind === "problems" && (
        <ProblemsDialog
          problems={problems}
          content={content}
          onFix={fix}
          onClose={() => setConfirm(null)}
        />
      )}
      {confirm?.kind === "import" && (
        <ImportDialog survey={saved} onDone={imported} onClose={() => setConfirm(null)} />
      )}
      {(confirm?.kind === "publish" || confirm?.kind === "section") && (
        <Dialog
          title={
            confirm.kind === "publish"
              ? t("Editor.publishTitle", { number: (saved.versions[0]?.version_number ?? 0) + 1 })
              : t("Editor.removeSectionQuestion")
          }
          onClose={() => setConfirm(null)}
        >
          <Form
            submit={confirm.kind === "publish" ? t("Editor.publish") : t("Editor.removeSection")}
            onSubmit={async () => {
              setConfirm(null);
              if (confirm.kind === "publish") return run(publish);
              const { id } = confirm.section;
              edit((c) => ({ ...c, sections: c.sections.filter((s) => s.id !== id) }));
            }}
            actions={
              <button type="button" className="secondary" onClick={() => setConfirm(null)}>
                {t("Common.cancel")}
              </button>
            }
          >
            {confirm.kind === "publish" && <p>{t("Editor.publishText")}</p>}
          </Form>
        </Dialog>
      )}
    </>
  );
}

const SETTINGS = "survey-settings";

/** Scrolls to a part of the editor, puts the cursor into its first empty field and lights it up. */
function showPlace(id: string) {
  const place = document.getElementById(id);
  if (!place) return;
  const fields = [
    ...place.querySelectorAll<HTMLInputElement>("input:not([type=checkbox]), textarea"),
  ];
  const field = fields.find((item) => !item.value.trim()) ?? fields[0];
  (field ?? place).scrollIntoView?.({ block: "center" });
  field?.focus({ preventScroll: true });
  const light = { outline: "4px solid var(--accent)", outlineOffset: "6px" };
  place.animate?.([light, light, { ...light, outlineColor: "transparent" }], 2500);
}

type PreviewProps = { content: Content; isTest: boolean; onClose: () => void };

function Preview({ content, isTest, onClose }: PreviewProps) {
  const t = useTranslations("Editor");
  const locale = useLocale();
  const [language, setLanguage] = useState(languageFor(content, locale));
  const [answers, setAnswers] = useState<Answers>({});
  useEffect(() => {
    // In braces: new browsers return a promise here, and React would run it as a clean-up.
    window.scrollTo(0, 0);
  }, []);
  return (
    <>
      <div className="toolbar">
        <p role="status">
          {t(isTest ? "testPreview" : "previewNote")}{" "}
          {content.shuffle_options && t("previewShuffled")}
        </p>
        <div className="actions">
          <button type="button" onClick={onClose}>
            {t("backToEdit")}
          </button>
          <LanguageChoice content={content} language={language} onChange={setLanguage} />
        </div>
      </div>
      <SurveyForm
        content={content}
        language={language}
        answers={answers}
        onChange={(id, value) => setAnswers((old) => ({ ...old, [id]: value }))}
      />
    </>
  );
}
