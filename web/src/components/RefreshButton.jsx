/**
 * Кнопка-іконка «Оновити» для тулбарів списків: сіре коло 38 px з іконкою ↻.
 * Підпис дії — у aria-label і підказці (title), щоб кнопка лишалася доступною.
 */
export default function RefreshButton({ label, onClick, disabled = false }) {
  return (
    <button
      type="button"
      className="secondary icon-btn"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        focusable="false"
      >
        <path d="M20 11a8 8 0 1 0-2.3 5.7" />
        <path d="M20 4v7h-7" />
      </svg>
    </button>
  );
}
