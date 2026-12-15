import { Check, ChevronDown } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

// options: [{value, label}]
export default function MultiSelect({ label, options = [], value = [], onChange }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])
  const toggle = (v) => onChange(value.includes(v) ? value.filter((x) => x !== v) : [...value, v])
  const summary = value.length === 0 ? 'All' : value.length === 1 ? options.find((o) => o.value === value[0])?.label : `${value.length} selected`
  return (
    <div className="relative" ref={ref}>
      <button type="button" onClick={() => setOpen((o) => !o)}
        className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs ${value.length ? 'border-brand-500 bg-brand-50 text-brand-700' : 'border-slate-300 bg-white text-slate-700'}`}>
        <span className="text-ink-muted">{label}:</span><span className="font-medium max-w-[9rem] truncate">{summary}</span>
        <ChevronDown className="h-3.5 w-3.5" />
      </button>
      {open && (
        <div className="absolute z-30 mt-1 w-60 rounded-lg border border-slate-200 bg-white shadow-lg p-1 max-h-72 overflow-auto">
          {options.map((o) => (
            <button key={o.value} type="button" onClick={() => toggle(o.value)}
              className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-slate-50 text-left">
              <span className={`flex h-4 w-4 items-center justify-center rounded border ${value.includes(o.value) ? 'bg-brand-500 border-brand-500' : 'border-slate-300'}`}>
                {value.includes(o.value) && <Check className="h-3 w-3 text-white" />}
              </span>
              {o.label}
            </button>
          ))}
          {value.length > 0 && <button type="button" className="w-full text-xs text-brand-600 py-1.5 hover:underline" onClick={() => onChange([])}>Clear</button>}
        </div>
      )}
    </div>
  )
}
