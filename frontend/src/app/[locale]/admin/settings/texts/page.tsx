"use client";

import { useLocale, useTranslations } from "next-intl";
import { Fragment, useState } from "react";
import { Dialog } from "@/components/dialog";
import { Field, Form } from "@/components/form";
import { Icon } from "@/components/icon";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { Pill } from "@/components/pill";
import { useRouter } from "@/i18n/navigation";
import { ApiError, apiFetch } from "@/lib/api";
import { usePaged } from "@/lib/paging";
import type { Language } from "@/lib/survey";
import { GROUPS, placeOf, type GroupId, type Place } from "@/lib/text-groups";
import { fits, flatten, places, type Texts } from "@/lib/texts";
import { useApi } from "@/lib/use-api";
import ky from "../../../../../../messages/ky.json";
import ru from "../../../../../../messages/ru.json";
import { toast } from "@/components/toasts";

type Both = Record<Language, Texts>;
type Answer = { changed: Both; letters: Both };
type Row = {
  key: string;
  place: Place;
  original: Record<Language, string>;
  now: Record<Language, string>;
};

const LANGUAGES: Language[] = ["ru", "ky"];
const PAGES: Both = {
  ru: Object.fromEntries(flatten(ru)),
  ky: Object.fromEntries(flatten(ky)),
};
const isLetter = (key: string) => key.startsWith("Mail.");
/** "Mail.RESET.body" → "Mail.RESET.subject" */
const letterSubject = (key: string) => key.replace(/\.[^.]+$/, ".subject");
const isChanged = ({ original, now }: Row) => now.ru !== original.ru || now.ky !== original.ky;

function toRows({ changed, letters }: Answer): Row[] {
  const originals = { ru: { ...PAGES.ru, ...letters.ru }, ky: { ...PAGES.ky, ...letters.ky } };
  const rows = Object.keys(originals.ru).map((key) => {
    const original = { ru: originals.ru[key]!, ky: originals.ky[key]! };
    return {
      key,
      place: placeOf(key),
      original,
      now: { ru: changed.ru[key] ?? original.ru, ky: changed.ky[key] ?? original.ky },
    };
  });
  return rows.sort((a, b) => a.place.order - b.place.order);
}

export default function TextsPage() {
  const t = useTranslations();
  const locale = useLocale();
  const router = useRouter();
  const loaded = useApi<Answer>("/admin/texts");
  const [saved, setSaved] = useState<Answer | null>(null);
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState<GroupId | "changed">("menu");
  const [editing, setEditing] = useState<Row | null>(null);
  const data = saved ?? loaded.data;

  const wanted = search.trim().toLocaleLowerCase();
  const all = data ? toRows(data) : [];
  const changedCount = all.filter(isChanged).length;
  // The search looks in every part of the site at once.
  const rows = all.filter((row) =>
    wanted
      ? LANGUAGES.some((language) => row.now[language].toLocaleLowerCase().includes(wanted))
      : tab === "changed"
        ? isChanged(row)
        : row.place.group.id === tab,
  );
  const paged = usePaged(rows);
  const isMixed = !!wanted || tab === "changed";

  /** What stands over the texts of one page, window or letter. */
  function heading({ key, place }: Row) {
    const letter = isLetter(key) && all.find((row) => row.key === letterSubject(key));
    const part = letter ? letter.now[locale] : t(place.part.title);
    return isMixed ? `${t(`Texts.groups.${place.group.id}`)} → ${part}` : part;
  }

  return (
    <>
      <h1>{t("Texts.title")}</h1>
      <p className="lead">{t("Texts.lead")}</p>
      <div className="filters" role="search">
        <Field
          type="search"
          label={t("Texts.search")}
          value={search}
          onChange={(event) => {
            setSearch(event.currentTarget.value);
            paged.pager.go(1);
          }}
        />
      </div>
      <div className="text-groups" role="group" aria-label={t("Texts.tabs")}>
        {[...GROUPS, { id: "changed", icon: "edit" } as const].map(({ id, icon }) => (
          <button
            key={id}
            type="button"
            aria-pressed={!wanted && tab === id}
            onClick={() => {
              setTab(id);
              setSearch("");
              paged.pager.go(1);
            }}
          >
            <Icon name={icon} />
            <span>{t(`Texts.groups.${id}`)}</span>{" "}
            {id === "changed" && changedCount > 0 && <small>{changedCount}</small>}
          </button>
        ))}
      </div>
      {!data && <LoadState error={loaded.error} reload={loaded.reload} />}
      {data && (
        <h2>{wanted ? t("Texts.found", { count: rows.length }) : t(`Texts.groups.${tab}`)}</h2>
      )}
      {data && rows.length === 0 && (
        <p role="status" className="empty">
          {t(wanted ? "Texts.nothing" : "Texts.noneChanged")}
        </p>
      )}
      {rows.length > 0 && (
        <table className="site-texts">
          <thead>
            <tr>
              <th scope="col">Русский</th>
              <th scope="col">Кыргызча</th>
              <th scope="col">
                <span className="hidden">{t("Users.actions")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {paged.rows.map((row, index) => {
              const title = heading(row);
              const before = paged.rows[index - 1];
              return (
                <Fragment key={row.key}>
                  {(!before || heading(before) !== title) && (
                    <tr className="part">
                      <th scope="rowgroup" colSpan={3}>
                        {title}
                      </th>
                    </tr>
                  )}
                  <tr>
                    <td lang="ru">
                      {row.now.ru}
                      {isChanged(row) && (
                        <div lang={locale}>
                          <Pill state="PUBLISHED">{t("Texts.changed")}</Pill>
                        </div>
                      )}
                    </td>
                    <td lang="ky">{row.now.ky}</td>
                    <td>
                      <div className="row-actions">
                        <button
                          type="button"
                          aria-label={`${t("Texts.edit")}: ${row.now[locale]}`}
                          title={t("Texts.edit")}
                          onClick={() => setEditing(row)}
                        >
                          <Icon name="edit" />
                        </button>
                      </div>
                    </td>
                  </tr>
                </Fragment>
              );
            })}
          </tbody>
        </table>
      )}
      <Pager {...paged.pager} />
      {editing && (
        <EditText
          row={editing}
          onClose={() => setEditing(null)}
          onSave={async (texts) => {
            setSaved(
              await apiFetch<Answer>("/admin/texts", {
                method: "PUT",
                body: { key: editing.key, ...texts },
              }),
            );
            setEditing(null);
            toast("textSaved");
            // Shows the new words on this very page, in the menu too.
            router.refresh();
          }}
        />
      )}
    </>
  );
}

type EditProps = {
  row: Row;
  onClose: () => void;
  onSave: (texts: Record<Language, string | null>) => Promise<void>;
};

function EditText({ row, onClose, onSave }: EditProps) {
  const t = useTranslations();
  const [texts, setTexts] = useState(row.now);
  const kept = places(row.original.ru);
  return (
    <Dialog title={t("Texts.edit")} onClose={onClose}>
      <Form
        submit={t("Common.save")}
        onSubmit={() => {
          const chosen = { ru: null, ky: null } as Record<Language, string | null>;
          for (const language of LANGUAGES) {
            const [text, original] = [texts[language].trim(), row.original[language]];
            if (text === original) continue;
            // The backend knows the letters and checks them itself.
            if (!text || (!isLetter(row.key) && !fits(text, original, language))) {
              throw new ApiError(422, "bad_text", null);
            }
            chosen[language] = text;
          }
          return onSave(chosen);
        }}
        actions={
          <>
            <button type="button" className="secondary" onClick={onClose}>
              {t("Common.cancel")}
            </button>
            {(texts.ru !== row.original.ru || texts.ky !== row.original.ky) && (
              <button type="button" className="secondary" onClick={() => setTexts(row.original)}>
                {t("Texts.original")}
              </button>
            )}
          </>
        }
      >
        {LANGUAGES.map((language) => (
          <div className="field" key={language}>
            <label htmlFor={`text-${language}`}>{language === "ru" ? "Русский" : "Кыргызча"}</label>
            <textarea
              id={`text-${language}`}
              lang={language}
              rows={Math.min(14, 2 + Math.ceil(row.original[language].length / 50))}
              maxLength={4000}
              value={texts[language]}
              onChange={(event) => setTexts({ ...texts, [language]: event.currentTarget.value })}
            />
          </div>
        ))}
        {kept.length > 0 && (
          <p className="note">
            {t("Texts.keep")} <strong>{kept.map((name) => `{${name}}`).join(", ")}</strong>
          </p>
        )}
      </Form>
    </Dialog>
  );
}
