import { LinkButton, Notice } from "@/components/ui";

export default function NotFound() {
  return <Notice title="Такой страницы нет" action={<LinkButton href="/catalog" variant="primary">Открыть каталог</LinkButton>}>
    Ссылка неверна, или страницу удалили.</Notice>;
}
