import { redirect } from "next/navigation";

export default async function ProjectIndex({ params }: PageProps<"/[org]/[ws]/projects/[key]">) {
  const { org, ws, key } = await params;
  redirect(`/${org}/${ws}/projects/${key}/board`);
}
