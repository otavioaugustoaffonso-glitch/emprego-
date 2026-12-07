import type { MetadataRoute } from "next";

// Permite instalar o JobFinder na tela inicial do celular (abre em tela cheia, como um app).
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "JobFinder AI",
    short_name: "JobFinder",
    description: "Seu recrutador pessoal: vagas reais com compatibilidade explicada.",
    start_url: "/",
    display: "standalone",
    background_color: "#fafaf9",
    theme_color: "#17171a",
    lang: "pt-BR",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-maskable.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
