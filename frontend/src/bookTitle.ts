export function formatBookTitle(sourceName: string): string {
  const title = sourceName.replace(/\.pdf$/i, '').replace(/[_-]+/g, ' ').trim()
  return title || sourceName
}
