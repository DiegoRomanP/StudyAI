import type { EquationStepsStimulus } from "../../../api/adaptiveLearning";

interface EquationStepsProps {
  stimulus: EquationStepsStimulus;
  step: number;
  reduceMotion: boolean;
}

export function EquationSteps({ stimulus }: EquationStepsProps) {
  return <p>{stimulus.text_alternative}</p>;
}
