export const PASSWORD_REQUIREMENT =
    "Use 12-128 characters with uppercase and lowercase letters, a number, and a special character.";

export const isValidPassword = (password: string) =>
    password.length >= 12 &&
    password.length <= 128 &&
    /[a-z]/.test(password) &&
    /[A-Z]/.test(password) &&
    /\d/.test(password) &&
    /[^A-Za-z0-9]/.test(password);
