import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react';
import { useApp } from '../context/AppContext';

const styles = {
  success: { icon: CheckCircle2, color: 'text-success', ring: 'ring-emerald-100', bar: 'bg-success' },
  error: { icon: XCircle, color: 'text-danger', ring: 'ring-red-100', bar: 'bg-danger' },
  warning: { icon: AlertTriangle, color: 'text-warning', ring: 'ring-amber-100', bar: 'bg-warning' },
  info: { icon: Info, color: 'text-primary', ring: 'ring-blue-100', bar: 'bg-primary' },
};

export default function ToastHost() {
  const { toasts, dismissToast } = useApp();
  return (
    <div className="fixed bottom-4 right-4 z-[100] flex w-[calc(100%-2rem)] max-w-sm flex-col gap-2" aria-live="polite">
      {toasts.map((toast) => {
        const style = styles[toast.type] || styles.info;
        const Icon = style.icon;
        return (
          <div
            key={toast.id}
            className={`toast-in relative flex items-start gap-3 overflow-hidden rounded-xl border border-slate-200 bg-white p-4 pr-10 shadow-lift ring-1 ${style.ring}`}
          >
            <span className={`absolute left-0 top-0 h-full w-1 ${style.bar}`} />
            <Icon size={18} className={`mt-0.5 shrink-0 ${style.color}`} />
            <div className="min-w-0">
              <p className="text-sm font-bold text-navy">{toast.message}</p>
              {toast.description && <p className="mt-0.5 text-xs text-slate-500 leading-relaxed">{toast.description}</p>}
            </div>
            <button
              onClick={() => dismissToast(toast.id)}
              className="absolute right-2 top-2 rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
              aria-label="Dismiss notification"
            >
              <X size={14} />
            </button>
          </div>
        );
      })}
    </div>
  );
}
