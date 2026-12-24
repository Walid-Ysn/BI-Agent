import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart as RechartsLineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  BarChart3,
  Code2,
  Hash,
  LineChart as LineIcon,
  PieChart as PieIcon,
  ScatterChart as ScatterIcon,
  Table2,
} from "lucide-react";

import ResultTable from "./ResultTable.jsx";

const COLORS = [
  "#6ea8fe",
  "#5ac98f",
  "#e0b25a",
  "#ef8085",
  "#b58cff",
  "#4cc9f0",
  "#f78c6b",
  "#a3e635",
];

function isNumeric(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function detectColumns(widget) {
  const data = Array.isArray(widget.data) ? widget.data : [];
  const columns = widget.columns?.length ? widget.columns : Object.keys(data[0] || {});
  const numeric = columns.filter((column) => data.some((row) => isNumeric(row[column])));
  const text = columns.filter((column) => !numeric.includes(column));
  const xKey = columns.includes(widget.x_axis) ? widget.x_axis : text[0] || columns[0] || "";
  const yKey = columns.includes(widget.y_axis) ? widget.y_axis : numeric[0] || "";
  return { columns, numeric, text, xKey, yKey };
}

function formatValue(value) {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") return value.toLocaleString("fr-FR", { maximumFractionDigits: 2 });
  return String(value);
}

function KpiView({ data, columns, yKey, xKey }) {
  const value = data[0]?.[yKey];
  const label = columns.find((column) => column !== yKey) || xKey || yKey;
  return (
    <div className="widget-kpi">
      <p className="widget-kpi__value">{formatValue(value)}</p>
      <p className="widget-kpi__label">{label}</p>
    </div>
  );
}

export default function DynamicChartWidget({ widget }) {
  const data = Array.isArray(widget.data) ? widget.data : [];
  const { columns, numeric, xKey, yKey } = useMemo(() => detectColumns(widget), [widget]);
  const initialView = widget.chart_type || "bar";
  const [view, setView] = useState(initialView);

  const chartData = useMemo(
    () =>
      data.map((row) => ({
        ...row,
        [yKey]: yKey ? Number(row[yKey]) : null,
      })),
    [data, yKey],
  );

  const views = useMemo(() => {
    const base = [
      { id: "bar", label: "Barres", icon: BarChart3 },
      { id: "line", label: "Ligne", icon: LineIcon },
      { id: "pie", label: "Camembert", icon: PieIcon },
      { id: "table", label: "Tableau", icon: Table2 },
    ];
    if (widget.chart_type === "scatter") {
      base.splice(3, 0, { id: "scatter", label: "Nuage", icon: ScatterIcon });
    }
    if (widget.chart_type === "kpi") {
      base.unshift({ id: "kpi", label: "KPI", icon: Hash });
    }
    return base;
  }, [widget.chart_type]);

  function renderView() {
    if (!data.length) {
      return <p className="widget-empty">Aucune donnée retournée.</p>;
    }

    if (view === "kpi") {
      return <KpiView data={data} columns={columns} yKey={yKey} xKey={xKey} />;
    }

    if (view === "table" || !yKey || !numeric.includes(yKey)) {
      return <ResultTable columns={columns} rows={data} />;
    }

    if (view === "pie") {
      return (
        <ResponsiveContainer width="100%" height={280}>
          <PieChart>
            <Pie
              data={chartData}
              dataKey={yKey}
              nameKey={xKey}
              cx="50%"
              cy="50%"
              outerRadius={95}
              label
            >
              {chartData.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
              ))}
            </Pie>
            <Tooltip />
            <Legend />
          </PieChart>
        </ResponsiveContainer>
      );
    }

    if (view === "scatter") {
      return (
        <ResponsiveContainer width="100%" height={280}>
          <ScatterChart margin={{ top: 10, right: 20, bottom: 10, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(238,240,245,0.08)" />
            <XAxis dataKey={xKey} type="number" name={xKey} />
            <YAxis dataKey={yKey} type="number" name={yKey} />
            <Tooltip cursor={{ strokeDasharray: "3 3" }} />
            <Legend />
            <Scatter name={widget.title || yKey} data={chartData} fill={COLORS[0]} />
          </ScatterChart>
        </ResponsiveContainer>
      );
    }

    if (view === "line") {
      return (
        <ResponsiveContainer width="100%" height={280}>
          <RechartsLineChart data={chartData} margin={{ top: 10, right: 20, bottom: 10, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(238,240,245,0.08)" />
            <XAxis dataKey={xKey} />
            <YAxis />
            <Tooltip />
            <Legend />
            <Line type="monotone" dataKey={yKey} stroke={COLORS[0]} strokeWidth={2} dot={false} />
          </RechartsLineChart>
        </ResponsiveContainer>
      );
    }

    return (
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={chartData} margin={{ top: 10, right: 20, bottom: 10, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(238,240,245,0.08)" />
          <XAxis dataKey={xKey} />
          <YAxis />
          <Tooltip />
          <Legend />
          <Bar dataKey={yKey} fill={COLORS[0]} radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    );
  }

  return (
    <article className="widget-card">
      <header className="widget-card__head">
        <div>
          <h3 className="widget-card__title">{widget.title || "Résultat"}</h3>
          <p className="widget-card__meta">
            {widget.chart_type}
            {widget.x_axis && widget.y_axis ? ` · ${widget.x_axis} → ${widget.y_axis}` : ""}
          </p>
        </div>
        <div className="widget-switcher" role="group" aria-label="Changer la visualisation">
          {views.map((option) => {
            const Icon = option.icon;
            return (
              <button
                key={option.id}
                type="button"
                className={`widget-switcher__btn ${view === option.id ? "is-active" : ""}`}
                onClick={() => setView(option.id)}
                title={option.label}
                aria-label={option.label}
                aria-pressed={view === option.id}
              >
                <Icon size={14} aria-hidden="true" />
              </button>
            );
          })}
        </div>
      </header>

      {widget.error ? (
        <p className="widget-error" role="alert">
          {widget.error}
        </p>
      ) : (
        <div className="widget-card__body">{renderView()}</div>
      )}

      {widget.sql_query && (
        <details className="widget-sql">
          <summary>
            <Code2 size={14} aria-hidden="true" /> Voir la requête SQL
          </summary>
          <pre className="sql-code" tabIndex={0}>
            <code>{widget.sql_query}</code>
          </pre>
        </details>
      )}
    </article>
  );
}
