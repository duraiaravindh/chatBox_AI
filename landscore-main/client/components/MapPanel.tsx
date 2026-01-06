import { Search, Pencil, Layers, Plus, Minus, Compass } from "lucide-react";
import { useState, useEffect, useRef } from "react";

export default function MapPanel() {
  const [searchValue, setSearchValue] = useState("");
  const mapRef = useRef(null);
  const mapInstance = useRef(null);

  useEffect(() => {
    if (mapInstance.current) return;

    if (!window.L) {
      console.error("Leaflet not loaded. Check CDN in index.html");
      return;
    }

    mapInstance.current = window.L.map(mapRef.current, {
      center: [13.0827, 80.2707], // Chennai
      zoom: 13,
      zoomControl: false,
    });

    window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(mapInstance.current);
  }, []);

  return (
    <div className="flex flex-col h-full bg-white border-r border-border">
      {/* Top Search & Controls */}
      <div className="p-3 sm:p-4 border-b border-border bg-gradient-to-r from-blue-50 to-cyan-50">
        <div className="flex items-center gap-2 w-full">
          {/* Search */}
          <div className="flex-1 relative">
            <Search
              size={16}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-primary"
            />
            <input
              type="text"
              placeholder="Address / Parcel"
              value={searchValue}
              onChange={(e) => setSearchValue(e.target.value)}
              className="w-full pl-9 pr-4 py-2 bg-white border border-border rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
            />
          </div>

          {/* Draw */}
          <button className="flex items-center gap-2 px-3 py-2 bg-white border rounded-lg text-sm">
            <Pencil size={16} />
            <span className="hidden sm:inline">Draw</span>
          </button>

          {/* Layers */}
          <button className="flex items-center gap-2 px-3 py-2 bg-white border rounded-lg text-sm">
            <Layers size={16} />
            <span className="hidden sm:inline">Layers</span>
          </button>
        </div>
      </div>

      {/* MAP */}
      <div className="flex-1 relative overflow-hidden">
        {/* Leaflet map container */}
        <div ref={mapRef} className="w-full h-full" />

        {/* Right-side controls */}
        <div className="absolute right-4 top-1/2 -translate-y-1/2 flex flex-col gap-2 z-[1000]">
          <button
            onClick={() => mapInstance.current?.zoomIn()}
            className="w-10 h-10 bg-white rounded-full shadow flex items-center justify-center"
          >
            <Plus size={20} />
          </button>

          <button
            onClick={() => mapInstance.current?.zoomOut()}
            className="w-10 h-10 bg-white rounded-full shadow flex items-center justify-center"
          >
            <Minus size={20} />
          </button>

          <button
            onClick={() =>
              mapInstance.current?.setView([13.0827, 80.2707], 13)
            }
            className="w-10 h-10 bg-white rounded-full shadow flex items-center justify-center"
          >
            <Compass size={20} />
          </button>
        </div>

        {/* Location label */}
        <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
          <span className="text-xs font-medium text-gray-700 bg-white/70 px-2 py-1 rounded">
            Chennai, India
          </span>
        </div>
      </div>
    </div>
  );
}
