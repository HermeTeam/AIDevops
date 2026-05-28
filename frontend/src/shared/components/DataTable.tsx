export interface Column<T> {
  key: string;
  header: string;
  render: (item: T) => React.ReactNode;
}

export function DataTable<T>({ columns, items, empty }: { columns: Column<T>[]; items: T[]; empty?: string }) {
  if (items.length === 0) {
    return <div className="table-empty">{empty ?? "No rows"}</div>;
  }

  return (
    <div className="table-frame">
      <table>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.key}>{column.header}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((item, index) => (
            <tr key={index}>
              {columns.map((column) => (
                <td key={column.key}>{column.render(item)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
