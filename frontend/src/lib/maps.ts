export interface Place { address: string; lat: number; lon: number }

/** A small map from OpenStreetMap with the place in the middle. */
export const mapAddress = ({ lat, lon }: Place) => (
  `https://www.openstreetmap.org/export/embed.html?bbox=${(lon - 0.006).toFixed(5)},${(lat - 0.0032).toFixed(5)},${(lon + 0.006).toFixed(5)},${(lat + 0.0032).toFixed(5)}&layer=mapnik&marker=${lat},${lon}`
);
