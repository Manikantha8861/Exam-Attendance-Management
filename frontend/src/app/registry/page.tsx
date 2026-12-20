import { StudentRegistry } from "../../components/student-registry";

export default function RegistryPage() {
  return <main className="shell">
    <a href="/">Home</a>
    <h1>Student Master and examination registration</h1>
    <StudentRegistry />
  </main>;
}