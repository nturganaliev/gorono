"use client";

import { useLocale, useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { HeatTable } from "@/components/dashboard/heat-table";
import { Select } from "@/components/form";
import { Message } from "@/components/message";
import { Pager } from "@/components/pager";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import { usePaged } from "@/lib/paging";
import { placeName } from "@/lib/places";
import { leadingShare, percent, type QuestionResults, type Results } from "@/lib/results";
import { anyText, canHaveScale, type Language } from "@/lib/survey";
import { QuestionNumbers, QuestionResult } from "./question-result";

const MOST_PARTS = 6;

/** From bad to good, by the number of answers in the scale. */
const SCALES: Record<number, string[]> = {
  2: ["bad-2", "good-2"],
  3: ["bad-2", "middle", "good-2"],
  4: ["bad-2", "bad-1", "good-1", "good-2"],
  5: ["bad-2", "bad-1", "middle", "good-1", "good-2"],
  6: ["bad-2", "bad-1", "bad-0", "good-0", "good-1", "good-2"],
};

/** Parts of one bar make sense only if everybody chose one answer out of a few. */
const isBar = ({ type, options, answered }: QuestionResults) =>
  canHaveScale(type) && options.length > 1 && options.length <= MOST_PARTS && answered > 0;

/** The parts from left to right, bad ones first, each with its colour. */
function partsOf({ options, scale }: QuestionResults) {
  const ordered = scale === "BEST_FIRST" ? [...options].reverse() : options;
  return ordered.map((option, index) => ({
    ...option,
    tint: scale ? SCALES[options.length]![index]! : `kind-${index + 1}`,
  }));
}

/** Neighbours with the same answers share one legend. */
function grouped(questions: QuestionResults[], locale: Language) {
  const groups: { key: string; questions: QuestionResults[] }[] = [];
  for (const question of questions) {
    const key = isBar(question)
      ? JSON.stringify([question.scale, partsOf(question).map(({ text }) => anyText(text, locale))])
      : question.id;
    const last = groups.at(-1);
    if (last?.key === key) last.questions.push(question);
    else groups.push({ key, questions: [question] });
  }
  return groups;
}

const shareOf = (question: QuestionResults) => {
  const { count, answered } = leadingShare(question);
  return percent(count, answered);
};

type Props = { results: Results; onCompare: (id: string) => void };

/** The answers as pictures. Each question gets the one that suits its type. */
export function AnswersBoard({ results, onCompare }: Props) {
  const t = useTranslations("Results");
  const locale = useLocale();
  const { questions } = results;
  const isTest = results.assessment_type === "TEST";
  const bars = isTest ? [] : questions.filter(isBar);
  const compared = questions.filter(({ leading }) => leading.length > 0);
  return (
    <>
      <Main questions={isTest ? questions : bars} />
      {isTest && results.responses > 0 && <RightAnswers questions={questions} />}
      {bars.length > 0 && !bars.some(({ scale }) => scale) && (
        <p className="note">
          {t("noScales")} <Link href={`/admin/surveys/${results.survey_id}`}>{t("setScales")}</Link>
        </p>
      )}
      {grouped(isTest ? [] : questions, locale).map(({ questions: [first, ...others] }) =>
        first && isBar(first) ? (
          <Bars key={first.id} questions={[first, ...others]} />
        ) : (
          first && <QuestionResult key={first.id} question={first} />
        ),
      )}
      {(results.districts.length > 1 || results.earlier.length > 0) && compared.length > 0 && (
        <div className="board" data-wide="all">
          {results.districts.length > 1 && <Districts results={results} questions={compared} />}
          {results.earlier.length > 0 && (
            <Changes results={results} questions={compared} onCompare={onCompare} />
          )}
        </div>
      )}
      {!results.earlier.length && compared.length > 0 && (
        <p className="note">{t(isTest ? "testNoEarlier" : "noEarlier")}</p>
      )}
    </>
  );
}

/** The best and the worst answer in one sentence, if the survey says which answers are good. */
function Main({ questions }: { questions: QuestionResults[] }) {
  const t = useTranslations("Results");
  const locale = useLocale();
  const ranked = questions
    .filter(({ scale, right }) => scale || right)
    .map((question) => ({ text: anyText(question.text, locale), share: shareOf(question) }))
    .sort((a, b) => a.share - b.share);
  const [worst, best] = [ranked[0], ranked.at(-1)];
  if (!worst || !best || worst.share === best.share) return null;
  return (
    <Message tone="info">
      <strong>{t("mainTitle")}</strong>{" "}
      {t(questions[0]?.right ? "testMain" : "main", {
        worst: worst.text,
        worstShare: worst.share,
        best: best.text,
        bestShare: best.share,
      })}
    </Message>
  );
}

/** One line for each question of a test: how many were right. */
function RightAnswers({ questions }: { questions: QuestionResults[] }) {
  const t = useTranslations("Results");
  const locale = useLocale();
  return (
    <section className="card answers">
      <h2>{t("rightTitle")}</h2>
      <p>{t("rightText")}</p>
      {questions.map((question) => {
        const share = shareOf(question);
        return (
          <details key={question.id}>
            <summary>
              <h3>{anyText(question.text, locale)}</h3>
              <span className="parts" aria-hidden="true">
                {share < 100 && (
                  <span data-tint="bad-1" style={{ flexGrow: 100 - share }}>
                    {share <= 94 && 100 - share}
                  </span>
                )}
                {share > 0 && (
                  <span data-tint="good-2" style={{ flexGrow: share }}>
                    {share >= 6 && share}
                  </span>
                )}
              </span>
              <strong className="value">{share}%</strong>
            </summary>
            <QuestionNumbers question={question} />
          </details>
        );
      })}
      <p className="legend">
        <span>
          <i data-tint="bad-1" />
          {t("wrong")}
        </span>
        <span>
          <i data-tint="good-2" />
          {t("right")}
        </span>
      </p>
    </section>
  );
}

function Bars({ questions }: { questions: QuestionResults[] }) {
  const t = useTranslations("Results");
  const locale = useLocale();
  const scale = questions[0]!.scale;
  return (
    <section className="card answers">
      <p>{t(scale ? "barsScale" : "barsPlain")}</p>
      {questions.map((question) => (
        <details key={question.id}>
          <summary>
            <h3>{anyText(question.text, locale)}</h3>
            <span className="parts" aria-hidden="true">
              {partsOf(question)
                .filter(({ count }) => count > 0)
                .map(({ id, text, count, tint }) => {
                  const share = percent(count, question.answered);
                  return (
                    <span
                      key={id}
                      data-tint={tint}
                      style={{ flexGrow: count }}
                      title={`${anyText(text, locale)}: ${count} · ${share}%`}
                    >
                      {share >= 6 && share}
                    </span>
                  );
                })}
            </span>
            <strong className="value">{shareOf(question)}%</strong>
          </summary>
          <QuestionNumbers question={question} />
        </details>
      ))}
      <p className="legend">
        {partsOf(questions[0]!).map(({ id, text, tint }) => (
          <span key={id}>
            <i data-tint={tint} />
            {anyText(text, locale)}
          </span>
        ))}
      </p>
    </section>
  );
}

/** What the share is a share of: without a scale it differs from question to question. */
function Name({ question }: { question: QuestionResults }): ReactNode {
  const t = useTranslations("Results");
  const locale = useLocale();
  const lead = question.options.find(({ id }) => id === question.leading[0]);
  return (
    <>
      {anyText(question.text, locale)}
      {!question.scale && !question.right && lead && (
        <small>{t("answerIs", { text: anyText(lead.text, locale) })}</small>
      )}
    </>
  );
}

function Districts({ results, questions }: { results: Results; questions: QuestionResults[] }) {
  const t = useTranslations("Results");
  const locale = useLocale();
  const paged = usePaged(questions);
  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>{t("districts")}</h2>
          <p>{t(questions[0]?.right ? "testDistrictsText" : "districtsText")}</p>
        </div>
      </div>
      <HeatTable
        label={t("districts")}
        corner={t("question")}
        columns={results.districts.map(({ place }) => ({
          id: place.id,
          name: placeName(place, locale),
        }))}
        rows={paged.rows.map((question) => ({
          id: question.id,
          name: <Name question={question} />,
          cells: results.districts.map(({ shares }) => {
            const share = shares[question.id];
            return share ? { part: share.count, total: share.answered } : null;
          }),
        }))}
      />
      <Pager {...paged.pager} />
    </section>
  );
}

type ChangesProps = {
  results: Results;
  questions: QuestionResults[];
  onCompare: Props["onCompare"];
};

function Changes({ results, questions, onCompare }: ChangesProps) {
  const t = useTranslations("Results");
  const locale = useLocale();
  const paged = usePaged(questions);
  const { earlier, compared_with } = results;
  const chosen = earlier.find(({ id }) => id === compared_with);
  return (
    <section className="card changes">
      <div className="card-head">
        <div>
          <h2>{t("changes")}</h2>
          <p>
            {chosen &&
              t("changesText", {
                before: formatDate(chosen.opened_at),
                after: formatDate(results.opens_at),
              })}
          </p>
        </div>
      </div>
      {earlier.length > 1 && (
        <Select
          label={t("compareWith")}
          value={compared_with ?? ""}
          onChange={(event) => onCompare(event.currentTarget.value)}
        >
          {earlier.map(({ id, title, opened_at }) => (
            <option key={id} value={id}>
              {anyText(title, locale)} ({formatDate(opened_at)})
            </option>
          ))}
        </Select>
      )}
      <ul>
        {paged.rows.map((question) => (
          <Change key={question.id} question={question} />
        ))}
      </ul>
      <p className="legend">
        <span>
          <i data-dot="before" />
          {t("before")}
        </span>
        <span>
          <i data-dot="better" />
          {t("after")}
        </span>
        {questions.some(({ scale, right }) => scale || right) && (
          <span>
            <i data-dot="worse" />
            {t("worse")}
          </span>
        )}
      </p>
      <Pager {...paged.pager} />
    </section>
  );
}

function Change({ question }: { question: QuestionResults }) {
  const t = useTranslations("Results");
  const { before } = question;
  const hasGood = question.scale || question.right;
  if (!before) {
    return (
      <li>
        <div>
          <Name question={question} />
        </div>
        <span className="pill" data-tone="info">
          {t("isNew")}
        </span>
      </li>
    );
  }
  const was = percent(before.count, before.answered);
  const now = shareOf(question);
  const difference = now - was;
  // Without a scale more is neither better nor worse.
  const tone = !hasGood || !difference ? undefined : difference > 0 ? "better" : "worse";
  return (
    <li>
      <div>
        <Name question={question} />
      </div>
      <span className="track" aria-hidden="true">
        <span
          data-dot={tone ?? "better"}
          className="way"
          style={{ left: `${Math.min(was, now)}%`, width: `${Math.abs(difference)}%` }}
        />
        <i data-dot="before" style={{ left: `${was}%` }} />
        <i data-dot={tone ?? "better"} style={{ left: `${now}%` }} />
      </span>
      <span className="value">
        {was}% → {now}%{" "}
        <strong data-tone={tone}>
          {difference > 0 ? "+" : difference < 0 ? "−" : ""}
          {Math.abs(difference)}
        </strong>
      </span>
    </li>
  );
}
