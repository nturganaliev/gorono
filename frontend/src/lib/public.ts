import { newId, type Content, type SurveySettings } from "./survey";

export type PublicSurvey = {
  content: Content;
  anonymity_mode: SurveySettings["anonymity_mode"];
  due_at: string | null;
  seconds_left: number | null;
  grace_seconds: number;
  /** Not twice from one device. There is no account to check it by. */
  once: boolean;
};

const visitKey = (code: string) => `gorono-visit:${code}`;
const answeredKey = (code: string) => `gorono-answered:${code}`;

/** A random number of this visit: after a refresh the options stand in the same order. */
export function visitOf(code: string): string {
  try {
    const visit = sessionStorage.getItem(visitKey(code)) ?? newId();
    sessionStorage.setItem(visitKey(code), visit);
    return visit;
  } catch {
    return newId(); // the browser keeps nothing
  }
}

/** Forgets the visit and keeps only that there was an answer, not which one. */
export function rememberAnswered(code: string) {
  try {
    sessionStorage.removeItem(visitKey(code));
    localStorage.setItem(answeredKey(code), "1");
  } catch {
    // The browser keeps nothing.
  }
}

export function hasAnswered(code: string): boolean {
  try {
    return localStorage.getItem(answeredKey(code)) !== null;
  } catch {
    return false;
  }
}
