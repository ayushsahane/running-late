import { CircleMarker, MapContainer, TileLayer, Tooltip, useMap } from "react-leaflet";
import { useEffect } from "react";
import "leaflet/dist/leaflet.css";
import type { Vehicle } from "../api";
import { delayColor, delayText } from "../format";

function Recenter({ center, zoom }: { center: [number, number]; zoom: number }) {
  const map = useMap();
  useEffect(() => { map.setView(center, zoom); }, [center, zoom, map]);
  return null;
}

export function LiveMap({ vehicles, center, zoom }: { vehicles: Vehicle[]; center: [number, number]; zoom: number }) {
  // draw on-time dots first so late ones sit on top
  const sorted = [...vehicles].sort((a, b) => (a.delay_s ?? 0) - (b.delay_s ?? 0));
  return (
    <MapContainer center={center} zoom={zoom} className="livemap" scrollWheelZoom={false} preferCanvas>
      <Recenter center={center} zoom={zoom} />
      <TileLayer
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
        className="map-tiles"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
      />
      {sorted.map((v, i) => {
        const min = v.delay_s == null ? null : v.delay_s / 60;
        return (
          <CircleMarker key={i} center={[v.lat, v.lon]} radius={min != null && min >= 5 ? 6 : 4}
            pathOptions={{ color: "#FFFFFF", weight: 1, fillColor: delayColor(min), fillOpacity: 0.9 }}>
            <Tooltip>
              <strong>{v.route_name}</strong>{v.headsign ? ` to ${v.headsign}` : ""}<br />
              {delayText(min)}{v.stop_name ? ` approaching ${v.stop_name}` : ""}
            </Tooltip>
          </CircleMarker>
        );
      })}
    </MapContainer>
  );
}
