import { defineConfig } from "astro/config";
import sitemap from "@astrojs/sitemap";

export default defineConfig({
  site: process.env.SITE_URL || "https://pseo-network-three.vercel.app", // set to real domain before deploy
  integrations: [sitemap()],
});
