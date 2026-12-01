import type { FunctionPlotStimulus } from "../../../api/adaptiveLearning";

interface FunctionPlotProps {
  stimulus: FunctionPlotStimulus;
  step: number;
  reduceMotion: boolean;
}

export function FunctionPlot({ stimulus }: FunctionPlotProps) {
  return <p>{stimulus.text_alternative}</p>;
}
