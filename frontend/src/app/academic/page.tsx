import { AcademicCatalog } from "../../components/academic-catalog";

export default function AcademicPage() {
  return <main className="shell">
    <a href="/">Home</a>
    <h1>Academic Subject catalog</h1>
    <AcademicCatalog />
  </main>;
}