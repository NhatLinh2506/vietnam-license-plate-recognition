const percent = new Intl.NumberFormat("vi-VN", { style: "percent", maximumFractionDigits: 1 });
const count = new Intl.NumberFormat("vi-VN");

export function formatConfidence(value) {
  return value == null ? "—" : percent.format(value);
}

export function formatCount(value) {
  return value == null ? "—" : count.format(value);
}

export function formatTimestamp(value) {
  if (!value) return "—";
  const [date, time] = value.split("T");
  return `${date.split("-").reverse().join("/")} ${time?.slice(0, 8) ?? ""}`.trim();
}

export function displayPlate(plate) {
  return plate && plate !== "UNKNOWN" ? plate : "Chưa đọc được";
}
