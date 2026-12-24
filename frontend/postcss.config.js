import cascadeLayers from "@csstools/postcss-cascade-layers";
import autoprefixer from "autoprefixer";
import tailwindcss from "tailwindcss";

/**
 * The video player ships real CSS layers. Tailwind 3 takes every `@layer base` for its own, and styles without a layer
 * (all of ours) would win over them. So its layers become plain selectors that keep the same order.
 */
const flattenPlayerLayers = {
  postcssPlugin: "flatten-player-layers",
  async Once(root, { postcss }) {
    const from = root.source?.input.file;
    if (!from?.replace(/\\/g, "/").includes("/@videojs/")) return;
    const flat = await postcss([cascadeLayers()]).process(root.clone(), { from });
    root.removeAll();
    root.append(flat.root.nodes);
  },
};

export default {
  plugins: [flattenPlayerLayers, tailwindcss, autoprefixer],
};
