import { CarFront, Film, History, Image, LayoutDashboard, SquareParking, Video } from "lucide-react";

export const navigationGroups = [
  {
    label: "Vận hành",
    items: [
      { id: "dashboard", label: "Tổng quan", icon: LayoutDashboard },
      { id: "camera", label: "Camera trực tiếp", icon: Video },
      { id: "parking", label: "Quản lý bãi xe", icon: SquareParking },
    ],
  },
  {
    label: "Nhận diện AI",
    items: [
      { id: "recognize", label: "Nhận diện từ ảnh", icon: Image },
      { id: "video", label: "Nhận diện video", icon: Film },
    ],
  },
  {
    label: "Dữ liệu",
    items: [
      { id: "vehicles", label: "Quản lý phương tiện", icon: CarFront },
      { id: "history", label: "Lịch sử nhận diện", icon: History },
    ],
  },
];

export const pageLabels = Object.fromEntries(
  navigationGroups.flatMap(({ items }) => items.map(({ id, label }) => [id, label])),
);

export function getCurrentPage() {
  const page = window.location.hash.slice(1);
  return Object.hasOwn(pageLabels, page) ? page : "dashboard";
}
