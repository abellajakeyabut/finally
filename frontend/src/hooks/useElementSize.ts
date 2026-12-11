import { useLayoutEffect, useRef, useState } from 'react'

/**
 * Measures an element with ResizeObserver. Falls back to `fallback` when the
 * element has no layout (e.g. jsdom), so charts always render something.
 */
export function useElementSize<T extends HTMLElement>(fallback = { width: 400, height: 200 }) {
  const ref = useRef<T>(null)
  const [size, setSize] = useState(fallback)

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const measure = () => {
      const r = el.getBoundingClientRect()
      if (r.width > 0 && r.height > 0) {
        setSize((s) =>
          Math.round(s.width) === Math.round(r.width) && Math.round(s.height) === Math.round(r.height)
            ? s
            : { width: Math.floor(r.width), height: Math.floor(r.height) },
        )
      }
    }
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  return [ref, size] as const
}
