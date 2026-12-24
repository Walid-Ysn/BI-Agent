function formatCell(value) {
  if (value === null || value === undefined) {
    return "—";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

function isNumericColumn(rows, column) {
  const sample = rows.find((row) => row[column] !== null && row[column] !== undefined);
  return Boolean(sample) && typeof sample[column] === "number";
}

export default function ResultTable({ columns, rows }) {
  const headerColumns =
    columns && columns.length > 0 ? columns : Object.keys(rows[0] || {});

  return (
    <div
      className="table-wrap"
      role="region"
      aria-label="Résultats de la requête"
      tabIndex={0}
    >
      <table className="data-table">
        <caption className="sr-only">Résultats de la requête</caption>
        <thead>
          <tr>
            {headerColumns.map((column) => (
              <th
                key={column}
                scope="col"
                className={isNumericColumn(rows, column) ? "is-numeric" : undefined}
              >
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {headerColumns.map((column) => {
                const value = row[column];
                const classes = [];
                if (isNumericColumn(rows, column)) {
                  classes.push("is-numeric");
                }
                if (value === null || value === undefined) {
                  classes.push("is-null");
                }
                return (
                  <td key={column} className={classes.length ? classes.join(" ") : undefined}>
                    {formatCell(value)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
