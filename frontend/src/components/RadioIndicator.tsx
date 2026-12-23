
import "../styles/RadioIndicator.css";

type RadioIndicatorProps = {
  selected: boolean;
};

export default function RadioIndicator({
  selected,
}: RadioIndicatorProps) {
  return (
    <span
      className={`radio-indicator ${
        selected ? "is-selected" : ""
      }`}
      aria-hidden="true"
    />
  );
}
