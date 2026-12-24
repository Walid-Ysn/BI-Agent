import DynamicChartWidget from "./DynamicChartWidget.jsx";

export default function DashboardGrid({ widgets }) {
  if (!Array.isArray(widgets) || widgets.length === 0) {
    return null;
  }

  return (
    <div className={`dashboard-grid ${widgets.length === 1 ? "dashboard-grid--single" : ""}`}>
      {widgets.map((widget) => (
        <DynamicChartWidget key={widget.id} widget={widget} />
      ))}
    </div>
  );
}
