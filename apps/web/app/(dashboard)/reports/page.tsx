import { ReportCenter } from "@/components/workflows/report-center";

export default function ReportsPage() {
  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm text-muted-foreground">Exports and history</p>
        <h1 className="text-3xl font-semibold">Reports</h1>
      </div>
      <ReportCenter />
    </div>
  );
}
