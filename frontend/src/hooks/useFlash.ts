import { useEffect, useRef, useState } from 'react'

export const FLASH_MS = 500

type FlashClass = '' | 'flash-up' | 'flash-down'

/**
 * Returns 'flash-up' / 'flash-down' for FLASH_MS after `value` changes, then ''.
 * The class is cleared first and re-applied on the next frame so that the CSS
 * animation restarts even when consecutive ticks move in the same direction.
 */
export function useFlash(value: number | null | undefined): FlashClass {
  const prev = useRef<number | null | undefined>(value)
  const [cls, setCls] = useState<FlashClass>('')

  useEffect(() => {
    const old = prev.current
    prev.current = value
    if (value == null || old == null || value === old) return
    const next: FlashClass = value > old ? 'flash-up' : 'flash-down'
    setCls('')
    const raf = requestAnimationFrame(() => setCls(next))
    const timer = setTimeout(() => setCls(''), FLASH_MS)
    return () => {
      cancelAnimationFrame(raf)
      clearTimeout(timer)
    }
  }, [value])

  return cls
}
