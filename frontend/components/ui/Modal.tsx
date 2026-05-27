'use client'

/**
 * Accessible modal primitive.
 *
 * Wraps focus-trap-react to give every modal these guarantees:
 *
 *   - role="dialog" + aria-modal="true"                  (announces correctly)
 *   - aria-labelledby points at the title heading        (screen readers)
 *   - Focus is trapped inside the modal while open       (no tabbing out)
 *   - Focus returns to the element that opened it        (restoration)
 *   - Escape closes the modal                            (keyboard)
 *   - Click on the dimmed backdrop closes the modal      (mouse)
 *   - Click inside the dialog does NOT close it          (don't eat clicks)
 *   - Body scroll is locked while the modal is open      (prevents
 *     background pages from scrolling under iOS Safari)
 *
 * Pages still own their own content + styling via children. The Modal
 * shell takes care of the chrome (backdrop, card frame, title, close
 * button) so every modal in the app looks and behaves the same.
 */
import { ReactNode, useEffect, useId, useRef } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import FocusTrap from 'focus-trap-react'
import { X } from 'lucide-react'
import { HolographicCard } from '@/components/ui/HolographicCard'
import { clsx } from 'clsx'

export interface ModalProps {
  open: boolean
  onClose: () => void
  title: string
  description?: string
  children: ReactNode
  /** Tailwind max-width override. Default: max-w-md. */
  maxWidthClassName?: string
  /** Hide the chrome (title + close button). For purely-custom layouts. */
  hideHeader?: boolean
}

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  maxWidthClassName = 'max-w-md',
  hideHeader = false,
}: ModalProps) {
  const titleId = useId()
  const descriptionId = useId()
  const initialFocusRef = useRef<HTMLButtonElement>(null)

  // Lock body scroll while the modal is open. Restore on close.
  useEffect(() => {
    if (!open) return
    const original = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = original
    }
  }, [open])

  // Escape-to-close, registered at the document level so it works
  // even when focus is on something that swallows keydown.
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [open, onClose])

  return (
    <AnimatePresence>
      {open && (
        <FocusTrap
          focusTrapOptions={{
            // Restore focus to whatever opened the modal once it closes.
            returnFocusOnDeactivate: true,
            // Click-on-backdrop closes via onClose, which deactivates
            // the trap by unmounting. Don't fight that.
            clickOutsideDeactivates: false,
            escapeDeactivates: false,
            initialFocus: () => initialFocusRef.current ?? false,
          }}
        >
          <motion.div
            role="presentation"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.15 }}
            className="fixed inset-0 z-[999] flex items-center justify-center bg-black/80 backdrop-blur-sm p-4"
            onClick={onClose}
          >
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-labelledby={titleId}
              aria-describedby={description ? descriptionId : undefined}
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              transition={{ duration: 0.18, ease: 'easeOut' }}
              className={clsx('w-full', maxWidthClassName)}
              onClick={(e) => e.stopPropagation()}
            >
              <HolographicCard className="p-6">
                {!hideHeader && (
                  <div className="flex items-start justify-between mb-5">
                    <div>
                      <h2 id={titleId} className="text-xl font-unbounded text-white">
                        {title}
                      </h2>
                      {description && (
                        <p
                          id={descriptionId}
                          className="text-white/60 text-sm mt-1"
                        >
                          {description}
                        </p>
                      )}
                    </div>
                    <button
                      ref={initialFocusRef}
                      type="button"
                      onClick={onClose}
                      aria-label="Close dialog"
                      className="p-2 -m-2 rounded-lg text-white/60 hover:text-white hover:bg-white/5 transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-glow"
                    >
                      <X size={18} />
                    </button>
                  </div>
                )}
                {children}
              </HolographicCard>
            </motion.div>
          </motion.div>
        </FocusTrap>
      )}
    </AnimatePresence>
  )
}
