import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-md space-y-3 p-6">
      <h1 className="text-xl font-semibold">Esta página no existe</h1>
      <p className="text-slate-600">Puede que el enlace esté incompleto o sea antiguo.</p>
      <Link href="/" className="inline-flex min-h-11 items-center text-teal-800 underline">Volver al inicio</Link>
    </main>
  );
}
