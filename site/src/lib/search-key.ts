/**
 * Text for name filters: lower case, with dashes and other punctuation read as spaces, so
 * "Lucy Aquarius Form", "lucy -aquarius form-" and "Lucy-Aquarius" all find "Lucy -Aquarius Form-".
 * Used on both sides of the comparison (the stored name and what was typed). Kept apart from
 * data.ts so client scripts can import it without pulling in the data.
 */
export const searchKey = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
