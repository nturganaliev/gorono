"use client";

import { useTranslations } from "next-intl";
import type { Content, Problem } from "@/lib/survey";
import { Dialog } from "../dialog";

type Props = {
  problems: Problem[];
  content: Content;
  onFix: (problem: Problem) => void;
  onClose: () => void;
};

/** What keeps the survey from being published, each with a button that leads to it. */
export function ProblemsDialog({ problems, content, onFix, onClose }: Props) {
  const t = useTranslations();
  const questions = content.sections.flatMap((section) => section.questions);

  // An empty section is not worth a line of its own while there are no questions at all.
  const none = problems.some(({ code }) => code === "no_questions");
  const shown = problems.filter(({ code }) => !(none && code === "section_empty"));

  function place({ code, section_id, question_id }: Problem) {
    const question = questions.findIndex(({ id }) => id === question_id);
    if (question >= 0) return t("Editor.question", { number: question + 1 });
    const section = content.sections.findIndex(({ id }) => id === section_id);
    if (section >= 0) return t("Editor.section", { number: section + 1 });
    return t(code === "no_questions" ? "Editor.noQuestions" : "Editor.settings");
  }

  return (
    <Dialog title={t("Editor.notReady")} onClose={onClose}>
      <p>{t("Editor.problems")}</p>
      <ul className="problems">
        {shown.map((problem, index) => (
          <li key={index}>
            <div>
              <strong>{place(problem)}</strong>
              <br />
              {t(`Problems.${problem.code}`)}
            </div>
            <button
              type="button"
              className="small"
              aria-label={`${t("Editor.fix")}: ${place(problem)}`}
              onClick={() => onFix(problem)}
            >
              {t(problem.code === "no_questions" ? "Editor.addQuestion" : "Editor.fix")}
            </button>
          </li>
        ))}
      </ul>
      <div className="actions">
        <button type="button" className="secondary" onClick={onClose}>
          {t("Common.close")}
        </button>
      </div>
    </Dialog>
  );
}
