import { getMessages } from "../i18n.js";

/** Перемикач мови інтерфейсу UA / EN (FR-004). */
export default function LangSwitch({ lang, onChange }) {
  const t = getMessages(lang);
  return (
    <div className="lang-switch" role="group" aria-label={t.langSwitchLabel}>
      <button
        type="button"
        className={lang === "uk" ? "lang-btn active" : "lang-btn"}
        aria-pressed={lang === "uk"}
        onClick={() => onChange("uk")}
      >
        UA
      </button>
      <button
        type="button"
        className={lang === "en" ? "lang-btn active" : "lang-btn"}
        aria-pressed={lang === "en"}
        onClick={() => onChange("en")}
      >
        EN
      </button>
    </div>
  );
}

{/*Використання ШІ: перемикач мови згенеровано ШІ Gemini. Код перевірено учасником команди.*/}
