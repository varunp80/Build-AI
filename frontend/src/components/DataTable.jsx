import { Inbox } from 'lucide-react';

export default function DataTable({ columns, rows, emptyTitle = 'No records found', emptyHint, onRowClick, dense = false }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.key} scope="col" className={`th ${column.align === 'right' ? 'text-right' : ''}`}>
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr>
              <td colSpan={columns.length} className="px-4 py-14 text-center">
                <div className="flex flex-col items-center gap-2 text-slate-400">
                  <Inbox size={28} strokeWidth={1.5} />
                  <p className="font-semibold text-slate-600">{emptyTitle}</p>
                  {emptyHint && <p className="text-xs max-w-sm">{emptyHint}</p>}
                </div>
              </td>
            </tr>
          )}
          {rows.map((row, index) => (
            <tr
              key={row.id || row._key || index}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={`transition-colors ${onRowClick ? 'cursor-pointer hover:bg-blue-50/40' : 'hover:bg-slate-50/50'}`}
            >
              {columns.map((column) => (
                <td
                  key={column.key}
                  className={`td ${dense ? 'py-2.5' : ''} ${column.align === 'right' ? 'text-right' : ''} ${column.className || ''}`}
                >
                  {column.render ? column.render(row, index) : row[column.key] ?? '—'}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
