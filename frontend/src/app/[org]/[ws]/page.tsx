import { redirect } from "next/navigation";

export default async function WorkspaceIndex({ params }: PageProps<"/[org]/[ws]">) {
  const { org, ws } = await params;
  redirect(`/${org}/${ws}/home`);
}
