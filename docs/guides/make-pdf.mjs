// Makes docs/guides/pdf from ru|ky/{school,admin,deploy}.md: one guide per role, only with what it sees.
//   node docs/guides/make-pdf.mjs https://site.address
// Needs Node 22+ and Edge or Chrome (BROWSER=path). Screenshots are in images/, sample people only.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const site = process.argv[2] ?? "http://localhost:3000";
const browser =
  process.env.BROWSER ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";

const TITLES = {
  ru: {
    admin: "Инструкция для администратора Гороно",
    director: "Инструкция для директора",
    deputy: "Инструкция для завуча",
    teacher: "Инструкция для преподавателя",
    organizer: "Инструкция для организатора внеклассной работы",
    specialist: "Инструкция для специалиста центра развития",
    server: "Установка и обслуживание сервера",
  },
  ky: {
    admin: "Гороно администратору үчүн нускама",
    director: "Директор үчүн нускама",
    deputy: "Завуч үчүн нускама",
    teacher: "Мугалим үчүн нускама",
    organizer: "Класстан тышкаркы иштердин уюштуруучусу үчүн нускама",
    specialist: "Өнүктүрүү борборунун адиси үчүн нускама",
    server: "Серверге орнотуу жана тейлөө",
  },
};
const WORDS = {
  ru: { name: "Платформа Гороно", site: "Сайт", contents: "Содержание" },
  ky: { name: "Гороно платформасы", site: "Сайт", contents: "Мазмуну" },
};
const FILES = {
  admin: "1-administrator",
  director: "2-director",
  deputy: "3-zavuch",
  teacher: "4-teacher",
  organizer: "5-organizer",
  specialist: "6-specialist",
  server: "7-server",
};

/** [text in the common guide, text for this role]; every one must be found exactly once. */
const REPLACED = {
  ru: {
    school: ["## 6. Для директора и завуча", "## 6. Моя школа"],
    who: "Директор видит всех сотрудников своей школы, завуч — только преподавателей.",
    whoDirector: "В нём все сотрудники вашей школы.",
    whoDeputy: "В нём преподаватели вашей школы. Остальных сотрудников видит директор.",
    row: "| Что видят директор и завуч |",
    rowDirector: "| Что видит директор |",
    remind: "Директор, завуч или Гороно могут напомнить и раньше.",
    remindDirector: "Директор или Гороно могут напомнить и раньше.",
    remindNobody: "Гороно может напомнить и раньше.",
    register:
      "Заполните ФИО, должность, школу, email и пароль. Чтобы быстрее найти школу, сначала выберите область, район и село.",
    registerNoSchool: "Заполните ФИО, должность, email и пароль. Школу указывать не нужно.",
    own: "ФИО, email, школу и должность меняет только Гороно. Если вы перешли в другую школу или нашли ошибку, сообщите Гороно.",
    pin: " Ваша школа отмечена красной булавкой.",
    pinless: "Та же карта, но без булавки, есть",
    pinlessNoSchool: "Та же карта есть",
    ownNoSchool: "ФИО, email и должность меняет только Гороно. Если нашли ошибку, сообщите Гороно.",
  },
  ky: {
    school: ["## 6. Директор жана завуч үчүн", "## 6. Менин мектебим"],
    who: "Директор өз мектебинин бардык кызматкерлерин, завуч мугалимдерди гана көрөт.",
    whoDirector: "Анда мектебиңиздин бардык кызматкерлери бар.",
    whoDeputy: "Анда мектебиңиздин мугалимдери бар. Калган кызматкерлерди директор көрөт.",
    row: "| Директор менен завуч эмнени көрөт |",
    rowDirector: "| Директор эмнени көрөт |",
    remind: "Директор, завуч же Гороно андан эрте да эскерте алат.",
    remindDirector: "Директор же Гороно андан эрте да эскерте алат.",
    remindNobody: "Гороно андан эрте да эскерте алат.",
    register:
      "Аты-жөнүңүздү, кызматыңызды, мектебиңизди, email дарегиңизди жана сырсөздү жазыңыз. Мектепти тез табуу үчүн адегенде облусту, районду жана айылды тандаңыз.",
    registerNoSchool:
      "Аты-жөнүңүздү, кызматыңызды, email дарегиңизди жана сырсөздү жазыңыз. Мектепти көрсөтүүнүн кереги жок.",
    own: "Аты-жөнүн, emailди, мектепти жана кызматты Гороно гана өзгөртөт. Башка мектепке которулсаңыз же ката тапсаңыз, Гороного айтыңыз.",
    pin: " Сиздин мектебиңиз кызыл төөнөгүч менен белгиленген.",
    pinless: "Ушул эле карта, бирок төөнөгүчсүз, сайттын",
    pinlessNoSchool: "Ушул эле карта сайттын",
    ownNoSchool:
      "Аты-жөнүн, emailди жана кызматты Гороно гана өзгөртөт. Ката тапсаңыз, Гороного айтыңыз.",
  },
};

function replace(text, from, to) {
  if (text.split(from).length !== 2) throw new Error(`Expected once: ${from}`);
  return text.replace(from, () => to);
}

function textFor(role, lang) {
  const file = { admin: "admin.md", server: "deploy.md" }[role] ?? "school.md";
  let text = fs.readFileSync(path.join(here, lang, file), "utf8").replaceAll("\r\n", "\n");
  // The title and the line about the other language or the other roles are made anew.
  text = text.slice(text.indexOf("\n\n", text.indexOf("\n\n") + 2) + 2);
  if (role === "admin" || role === "server") return text;
  const r = REPLACED[lang];
  const leads = role === "director" || role === "deputy";
  if (leads) {
    text = replace(text, ...r.school);
    text = replace(text, r.who, role === "director" ? r.whoDirector : r.whoDeputy);
  } else {
    const start = text.indexOf(r.school[0]);
    const end = text.indexOf("## 7. ");
    if (start < 0 || end < start) throw new Error("No section for directors");
    text = text.slice(0, start) + text.slice(end).replace("## 7. ", "## 6. ");
  }
  if (role === "director" || role === "specialist") {
    const row = text.split("\n").filter((line) => line.startsWith(r.row));
    if (row.length !== 1) throw new Error(r.row);
    text = replace(text, `${row[0]}\n`, "");
    text = replace(text, r.remind, r.remindNobody);
  } else if (role !== "teacher") {
    text = replace(text, r.row, r.rowDirector);
    text = replace(text, r.remind, r.remindDirector);
  }
  if (role === "specialist") {
    text = replace(text, r.register, r.registerNoSchool);
    text = replace(text, r.own, r.ownNoSchool);
    text = replace(text, r.pin, "");
    text = replace(text, r.pinless, r.pinlessNoSchool);
  }
  return text;
}

/** Heading number → [image, after which block of that heading]. Same order in both languages. */
const shots = (role) =>
  role === "admin"
    ? {
        1.1: ["admin-settings", 1],
        2: ["admin-home", 1],
        "2b": ["admin-map", 2],
        5.1: ["admin-add", 2, "tall"],
        5.5: ["admin-users", 1],
        6.2: ["admin-editor", 3],
        6.4: ["admin-assign", 2],
        7: ["admin-result3", 4],
      }
    : role === "server"
      ? {}
      : {
          1: ["login", 1],
          ...(role === "specialist" ? {} : { 1.3: ["register", 1, "tall"] }),
          2: [`${role}-home`, 1],
          2.1: [`${role}-survey`, 1],
          4: [`${role}-map`, 2],
          5: [`${role}-account`, 2],
          ...(role === "director" || role === "deputy"
            ? { 6: [`${role}-school`, 2], "6b": [`${role}-people`, 4] }
            : {}),
        };

const escape = (s) => s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const inline = (s) =>
  escape(s)
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`(.+?)`/g, "<code>$1</code>");

function list(lines) {
  const ordered = /^\d+\. /.test(lines[0]);
  const items = [];
  for (const line of lines) {
    if (/^\s+- /.test(line)) items.at(-1).nested.push(line.replace(/^\s+- /, ""));
    else items.push({ text: line.replace(/^(\d+\.|-) /, ""), nested: [] });
  }
  const tag = ordered ? "ol" : "ul";
  const nested = (all) =>
    all.length ? `<ul>${all.map((x) => `<li>${inline(x)}</li>`).join("")}</ul>` : "";
  return `<${tag}>${items.map((i) => `<li>${inline(i.text)}${nested(i.nested)}</li>`).join("")}</${tag}>`;
}

function table(lines) {
  const cells = (line) =>
    line
      .slice(1, -1)
      .split("|")
      .map((c) => inline(c.trim()));
  const [head, , ...rows] = lines;
  const row = (line, tag) =>
    `<tr>${cells(line)
      .map((c) => `<${tag}>${c}</${tag}>`)
      .join("")}</tr>`;
  return `<table><thead>${row(head, "th")}</thead><tbody>${rows.map((x) => row(x, "td")).join("")}</tbody></table>`;
}

/** One paragraph of the text can hold a sentence, a list, a table and commands together. */
function block(lines) {
  const kind = (line) =>
    line.startsWith("|") ? table : /^(\s+- |\d+\. |- )/.test(line) ? list : sentence;
  const sentence = (all) => `<p>${inline(all.join(" "))}</p>`;
  const html = [];
  for (let i = 0; i < lines.length;) {
    let end = i + 1;
    if (lines[i].startsWith("```")) {
      while (!lines[end].startsWith("```")) end++;
      // An option such as --first-name must not be split between two lines.
      const code = escape(lines.slice(i + 1, end).join("\n"));
      html.push(`<pre>${code.replace(/--[a-z][\w-]*/g, "<span>$&</span>")}</pre>`);
      i = end + 1;
      continue;
    }
    const make = kind(lines[i]);
    while (end < lines.length && !lines[end].startsWith("```") && kind(lines[end]) === make) end++;
    html.push(make(lines.slice(i, end)));
    i = end;
  }
  return html.join("");
}

function page(role, lang) {
  const w = WORDS[lang];
  const wanted = shots(role);
  const used = new Set();
  const picture = (key) => {
    const [name, , tall] = wanted[key];
    used.add(key);
    const file = pathToFileURL(path.join(here, "images", `${lang}-${name}.jpg`)).href;
    if (!fs.existsSync(path.join(here, "images", `${lang}-${name}.jpg`))) throw new Error(name);
    return `<figure class="${tall ?? ""}"><img src="${file}" alt=""></figure>`;
  };
  const contents = [];
  const body = [];
  let [section, sub, count] = [0, 0, 0];
  for (const raw of textFor(role, lang).trim().split(/\n\n+/)) {
    const lines = raw.split("\n");
    while (lines[0]?.startsWith("#")) {
      const line = lines.shift();
      count = 0;
      if (line.startsWith("## ")) {
        [section, sub] = [section + 1, 0];
        contents.push(inline(line.slice(3).replace(/^\d+\. /, "")));
        body.push(`<h2>${inline(line.slice(3))}</h2>`);
      } else {
        sub += 1;
        body.push(`<h3>${inline(line.slice(4))}</h3>`);
      }
    }
    if (!lines.length) continue;
    body.push(block(lines));
    count += 1;
    const place = sub ? `${section}.${sub}` : `${section}`;
    for (const key of [place, `${place}b`]) if (wanted[key]?.[1] === count) body.push(picture(key));
  }
  const missed = Object.keys(wanted).filter((key) => !used.has(key));
  if (missed.length) throw new Error(`${role} ${lang}: no place for ${missed}`);
  const toc = contents.map((c) => `<li>${c}</li>`).join("");
  return `<!doctype html><html lang="${lang}"><meta charset="utf-8"><title>${TITLES[lang][role]}</title>
<style>
@page { size: A4; margin: 14mm 17mm 15mm }
body { margin: 0; color: #16253a; font: 10.3pt/1.45 "Segoe UI", "Noto Sans", sans-serif }
header { padding: 9mm 10mm 10mm; color: #fff; -webkit-print-color-adjust: exact;
  background: linear-gradient(135deg, #f0b429 25%, transparent 25%) 0 100% / 5mm 2.5mm repeat-x,
    linear-gradient(225deg, #f0b429 25%, transparent 25%) 0 100% / 5mm 2.5mm repeat-x, #0c3d55 }
header p { margin: 0; color: #d5e7ef }
h1 { margin: 1mm 0 3mm; font-size: 21pt; line-height: 1.2 }
nav { margin: 6mm 0; padding: 4mm 6mm; border-radius: 2mm; background: #eef4f7 }
nav b { color: #0c3d55 } nav ol { columns: 2; margin: 2mm 0 0; padding-left: 5mm } nav li { margin: 0 }
h2 { margin: 6mm 0 2mm; padding-bottom: 1mm; border-bottom: .5mm solid #f0b429; color: #0c3d55; font-size: 15pt }
h3 { margin: 4mm 0 1mm; color: #0f5f7d; font-size: 11.5pt }
h2, h3 { break-after: avoid } p { margin: 1.5mm 0; orphans: 3; widows: 3 }
ol, ul { margin: 1.5mm 0; padding-left: 6mm } li { margin: .8mm 0; break-inside: avoid }
table { width: 100%; margin: 3mm 0; border-collapse: collapse; font-size: 9.5pt }
th, td { padding: 1.4mm 2.5mm; border: .25mm solid #c9d6de; text-align: left; vertical-align: top }
th { background: #eef4f7 } tr { break-inside: avoid } thead { display: table-header-group }
pre span { white-space: nowrap }
pre { margin: 1.5mm 0; padding: 1.6mm 3mm; border-radius: 1.5mm; background: #eef4f7; break-inside: avoid;
  font: 9pt/1.4 Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere }
code { font: .92em Consolas, monospace; overflow-wrap: anywhere }
figure { margin: 4mm auto; width: 98mm; break-inside: avoid }
figure.tall { width: 82mm }
img { display: block; width: 100%; border: .25mm solid #c9d6de; border-radius: 1.5mm }
</style>
<header><p>${w.name}</p><h1>${TITLES[lang][role]}</h1><p>${w.site}: <strong>${escape(site)}</strong></p></header>
<nav><b>${w.contents}</b><ol>${toc}</ol></nav>
${body.join("\n")}</html>`;
}

const temporary = fs.mkdtempSync(path.join(os.tmpdir(), "guides-"));
const port = 9300 + Math.floor(Math.random() * 500);
const running = spawn(
  browser,
  ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${temporary}/profile`],
  { stdio: "ignore" },
);
try {
  let target;
  for (let i = 0; i < 50 && !target; i++) {
    await new Promise((r) => setTimeout(r, 300));
    const all = await fetch(`http://127.0.0.1:${port}/json`).then(
      (r) => r.json(),
      () => [],
    );
    target = all.find((t) => t.type === "page");
  }
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r) => (socket.onopen = r));
  const waiting = new Map();
  let loaded = () => {};
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (message.method === "Page.loadEventFired") loaded();
    waiting.get(message.id)?.(message.result);
  };
  let id = 0;
  const call = (method, params = {}) =>
    new Promise((r) => {
      waiting.set(++id, r);
      socket.send(JSON.stringify({ id, method, params }));
    });
  await call("Page.enable");
  fs.mkdirSync(path.join(here, "pdf"), { recursive: true });
  for (const lang of ["ru", "ky"]) {
    for (const role of Object.keys(FILES)) {
      const html = path.join(temporary, `${role}-${lang}.html`);
      fs.writeFileSync(html, page(role, lang));
      const done = new Promise((r) => (loaded = r));
      await call("Page.navigate", { url: pathToFileURL(html).href });
      await done;
      const footer = `<div style="width:100%;padding:0 17mm;font:8pt Segoe UI;color:#5a6b7b;display:flex;justify-content:space-between"><span>${TITLES[lang][role]}</span><span class="pageNumber"></span></div>`;
      const { data } = await call("Page.printToPDF", {
        preferCSSPageSize: true,
        printBackground: true,
        displayHeaderFooter: true,
        headerTemplate: "<span></span>",
        footerTemplate: footer,
      });
      const file = `${FILES[role]}-${lang}.pdf`;
      fs.writeFileSync(path.join(here, "pdf", file), Buffer.from(data, "base64"));
      console.log(file, `${Math.round((data.length * 0.75) / 1024)} KB`);
    }
  }
  await call("Browser.close");
} finally {
  running.kill();
}
