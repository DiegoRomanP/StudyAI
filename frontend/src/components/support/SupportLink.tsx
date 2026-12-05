export function SupportLink() {
  const url: string | undefined = import.meta.env.VITE_SUPPORT_URL;
  if (!url?.startsWith("https://")) return null;
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center underline hover:text-text-primary">
      Apoyar el proyecto
    </a>
  );
}
