import { Notifications } from "@/components/notifications";
import { PageHeader } from "@/components/ui";

export default function NotificationsPage() {
  return (
    <>
      <PageHeader title="Notifications" description="Alert your team when a scan finds something new, a fixed issue returns, or a scan fails." />
      <Notifications />
    </>
  );
}
