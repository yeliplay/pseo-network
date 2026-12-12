import { defineConfig } from "astro/config";
import sitemap from "@astrojs/sitemap";

export default defineConfig({
  site: process.env.SITE_URL || "https://example.com", // set to real domain before deploy
  integrations: [sitemap()],
});
