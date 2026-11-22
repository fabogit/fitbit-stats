import { useState, useEffect } from "react";
import { TrendChart } from "../charts/TrendChart";
import { EnergyChart } from "../charts/EnergyChart";
import { WeightChart } from "../charts/WeightChart";
import { SleepChart } from "../charts/SleepChart";
import { PhysiologyChart } from "../charts/PhysiologyChart";
import { ChartWrapper } from "../ChartWrapper";
import { useAppSelector } from "@/store/store";
import { NoDataState } from "../NoDataState";
import { selectFilteredData } from "@/features/dashboard/dashboardSlice";
import { memo } from "react";

type ChartKey = "trend" | "physiology" | "sleep" | "energy" | "weight";

export const TimelineView = memo(function TimelineView({ onAction }: { onAction?: () => void }) {
  const filteredData = useAppSelector(selectFilteredData);
  const SYNC_ID = "main-timeline-sync";
  const STORAGE_KEY = "fitbit-timeline-order";

  const defaultOrder: ChartKey[] = [
    "trend",
    "physiology",
    "sleep",
    "energy",
    "weight",
  ];

  const [chartOrder, setChartOrder] = useState<ChartKey[]>(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      try {
        const parsed: unknown = JSON.parse(saved);
        // Every chart exactly once; anything else (an old format, a hand edit) is not an order.
        if (
          Array.isArray(parsed) &&
          parsed.length === defaultOrder.length &&
          defaultOrder.every((key) => parsed.includes(key))
        ) {
          return parsed as ChartKey[];
        }
        console.warn("Ignoring the saved chart order: it is not a list of the five charts");
      } catch (e) {
        console.warn("Ignoring the saved chart order: it could not be read", e);
      }
    }
    return defaultOrder;
  });

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(chartOrder));
  }, [chartOrder]);

  if (filteredData.length === 0) {
    return <NoDataState onAction={onAction} />;
  }

  const moveUp = (index: number) => {
    if (index === 0) return;
    const newOrder = [...chartOrder];
    [newOrder[index - 1], newOrder[index]] = [
      newOrder[index],
      newOrder[index - 1],
    ];
    setChartOrder(newOrder);
  };

  const moveDown = (index: number) => {
    if (index === chartOrder.length - 1) return;
    const newOrder = [...chartOrder];
    [newOrder[index + 1], newOrder[index]] = [
      newOrder[index],
      newOrder[index + 1],
    ];
    setChartOrder(newOrder);
  };

  const chartComponents: Record<ChartKey, React.ReactNode> = {
    trend: <TrendChart syncId={SYNC_ID} />,
    physiology: <PhysiologyChart syncId={SYNC_ID} />,
    sleep: <SleepChart syncId={SYNC_ID} />,
    energy: <EnergyChart syncId={SYNC_ID} />,
    weight: <WeightChart syncId={SYNC_ID} />,
  };

  return (
    <div className="space-y-6 pb-10 animate-in fade-in slide-in-from-bottom-4 duration-500">
      {chartOrder.map((key, index) => (
        <ChartWrapper
          key={key}
          isFirst={index === 0}
          isLast={index === chartOrder.length - 1}
          onMoveUp={() => moveUp(index)}
          onMoveDown={() => moveDown(index)}
        >
          {chartComponents[key]}
        </ChartWrapper>
      ))}
    </div>
  );
});
