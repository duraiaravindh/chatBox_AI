import Header from "@/components/Header";
import MapPanel from "@/components/MapPanel";
import AIAssistantPanel from "@/components/AIAssistantPanel";
import { useState, useRef } from "react";
import { Menu, X, GripVertical } from "lucide-react";

export default function Index() {
  const [showAssistant, setShowAssistant] = useState(true);
  const [splitPosition, setSplitPosition] = useState(50);
  const containerRef = useRef<HTMLDivElement>(null);
  const isDraggingRef = useRef(false);

  const handleMouseDown = () => {
    isDraggingRef.current = true;
  };

  const handleMouseUp = () => {
    isDraggingRef.current = false;
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!isDraggingRef.current || !containerRef.current) return;

    const container = containerRef.current;
    const rect = container.getBoundingClientRect();
    const newPosition = ((e.clientX - rect.left) / rect.width) * 100;

    // Constrain between 30% and 70%
    if (newPosition >= 30 && newPosition <= 70) {
      setSplitPosition(newPosition);
    }
  };

  return (
    <div className="flex flex-col h-screen bg-white">
      {/* Header */}
      <Header />

      {/* Main Content Area */}
      <div
        ref={containerRef}
        className="flex flex-1 overflow-hidden"
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
      >
        {/* Map Panel - Left side */}
        <div
          className="min-w-0 flex flex-col lg:flex"
          style={{ width: `${splitPosition}%` }}
        >
          <MapPanel />
        </div>

        {/* Resizable Divider */}
        <div
          onMouseDown={handleMouseDown}
          className="hidden lg:flex items-center justify-center w-1 bg-border hover:bg-primary cursor-col-resize hover:w-1.5 transition-all duration-200 group"
        >
          <GripVertical
            size={16}
            className="text-primary opacity-0 group-hover:opacity-100 transition-opacity"
          />
        </div>

        {/* AI Assistant Panel - Right side */}
        <div
          className={`min-w-0 flex flex-col lg:flex ${
            !showAssistant ? "hidden lg:flex" : "flex"
          } transition-all duration-300`}
          style={{ width: `calc(${100 - splitPosition}%)` }}
        >
          <AIAssistantPanel />
        </div>

        {/* Mobile toggle button */}
        <button
          onClick={() => setShowAssistant(!showAssistant)}
          className="lg:hidden absolute bottom-6 right-6 p-3 bg-primary text-white rounded-lg shadow-lg"
        >
          {showAssistant ? <Menu size={20} /> : <X size={20} />}
        </button>
      </div>
    </div>
  );
}
