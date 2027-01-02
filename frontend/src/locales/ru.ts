import type { Freshness, Status } from "@/lib/types";

export const compatibilityLabel: Record<Status | "not_checked", string> = {
  compatible: "Подходит", warning: "Есть нюансы", incompatible: "Не подходит", unknown: "Не хватает данных",
  not_checked: "Не с чем сверить",
};
export const verdictTitle: Record<Status, string> = {
  compatible: "Проверенные детали совместимы", warning: "Совместимо, но есть нюансы",
  incompatible: "Есть несовместимые детали", unknown: "Проверено не всё: не хватает данных",
};
export const freshnessLabel: Record<Freshness, string> = {
  fresh: "Цена свежая", aging: "Цена могла измениться", stale: "Цена устарела", unknown: "Цена не проверялась",
};
export const availabilityLabel: Record<string, string> = {
  in_stock: "В наличии", on_order: "Под заказ", out_of_stock: "Нет в наличии", unknown: "Наличие неизвестно",
};
export const conditionLabel: Record<string, string> = { new: "Новый", used: "Б/у", refurbished: "Восстановленный" };
export const categoryOne: Record<string, string> = {
  cpu: "Процессор", gpu: "Видеокарта", motherboard: "Материнская плата", ram: "Оперативная память", ssd: "SSD",
  hdd: "Жёсткий диск", psu: "Блок питания", case: "Корпус", cooler: "Кулер", fan: "Вентиляторы", monitor: "Монитор",
};
export const cooler: Record<string, string> = { air: "Воздушный", liquid: "Жидкостный" };
