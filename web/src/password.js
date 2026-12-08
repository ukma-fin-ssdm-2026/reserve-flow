/** Перевірка надійності пароля на клієнті — ті самі правила, що й security.validate_password_strength. */
export function passwordProblems(password) {
  const problems = [];
  if (password.length < 8) problems.push("tooShort");
  if (!/\p{L}/u.test(password)) problems.push("noLetter");
  if (!/\p{Nd}/u.test(password)) problems.push("noDigit");
  if (new TextEncoder().encode(password).length > 72) problems.push("tooLong");
  return problems;
}
