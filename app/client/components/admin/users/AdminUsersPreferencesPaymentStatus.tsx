import type { UserPreferences } from "@client/templates/AdminUsersPreferences";
import React from "react";
import { AdminTableCheckbox } from "../tables/AdminTableCheckbox";
import { useTogglePaymentAcceptedMutation } from "./AdminUsersMutations";

interface AdminUsersPreferencesPaymentStatus {
  preferences: UserPreferences;
  togglePaymentAcceptedCommand: string;

  onPaymentAcceptedChange: (
    userPreferencesId: number,
    newPaymentAccepted: boolean,
  ) => void;
}

export const AdminUsersPreferencesPaymentStatus = ({
  preferences,
  togglePaymentAcceptedCommand,
  onPaymentAcceptedChange,
}: AdminUsersPreferencesPaymentStatus) => {
  const togglePaymentAcceptedMutation = useTogglePaymentAcceptedMutation(
    togglePaymentAcceptedCommand,
    onPaymentAcceptedChange,
  );

  return (
    <AdminTableCheckbox
      isChecked={preferences.paymentAccepted}
      isPending={togglePaymentAcceptedMutation.isPending}
      onToggle={() => togglePaymentAcceptedMutation.mutate(preferences)}
    />
  );
};
