import { AllocationWorkspace } from "../../components/allocation-workspace";
import { AllocationManagement } from "../../components/allocation-management";

export default function AllocationPage() {
  return <main className="shell"><a href="/">Home</a>
    <h1>Examination allocation</h1><AllocationManagement /><AllocationWorkspace /></main>;
}