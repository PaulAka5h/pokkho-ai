/**
 * Run a backend call and read its optional detail. The call is awaited FIRST: writing
 * an optional call on `detailOf` that takes the call as its argument skips it entirely when `detailOf` is undefined (optional
 * chaining short-circuits its arguments), which made every mutation without a detail
 * (add, confirm, edit and reject a fact) report success without reaching the API.
 */
export async function runCall<T>(
  call: () => Promise<T>,
  detailOf?: (value: T) => string | undefined,
): Promise<string | undefined> {
  const value = await call();
  return detailOf ? detailOf(value) : undefined;
}
