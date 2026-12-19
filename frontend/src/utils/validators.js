export const PASSWORD_POLICY_HINT =
  'Password must be at least 8 characters and include letters, numbers, and a special character (e.g. @, #, !, $).';

export function getPasswordChecks(pw = '') {
  return {
    minLength: pw.length >= 8,
    hasLetter: /[A-Za-z]/.test(pw),
    hasNumber: /\d/.test(pw),
    hasSpecial: /[^A-Za-z0-9\s]/.test(pw),
  };
}

export function isStrongPassword(pw = '') {
  const c = getPasswordChecks(pw);
  return c.minLength && c.hasLetter && c.hasNumber && c.hasSpecial;
}

export function getPasswordValidationError(pw = '') {
  if (!pw || pw.length < 8) {
    return 'Password must be at least 8 characters.';
  }
  const c = getPasswordChecks(pw);
  if (!c.hasNumber || !c.hasSpecial) {
    return 'Password must include numbers and special characters (e.g. @, #, !, $).';
  }
  if (!c.hasLetter) {
    return 'Password must include letters, numbers, and special characters (e.g. @, #, !, $).';
  }
  return '';
}
