/** One titled value. `id` is stable; `label` is the title the user can edit. */
export interface ProfileFieldData {
  id: string
  label: string
  value: unknown
}

/** A titled group of fields, in display order. */
export interface ProfileSectionData {
  id: string
  title: string
  fields: ProfileFieldData[]
}

/** Copy of `items` with the item at `index` moved by `offset`; unchanged if out of range. */
export function moveItem<T>(items: T[], index: number, offset: number): T[] {
  const target = index + offset
  if (index < 0 || index >= items.length || target < 0 || target >= items.length) return items
  const next = [...items]
  const [moved] = next.splice(index, 1)
  next.splice(target, 0, moved)
  return next
}
