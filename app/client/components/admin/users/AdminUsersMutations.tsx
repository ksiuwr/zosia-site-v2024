import { showCustomToast } from "@client/components/CustomToast";
import type { UserPreferences } from "@client/templates/AdminUsersPreferences";
import { zosiaApi, zosiaApiRoutes } from "@client/utils/zosiaApi";
import { useMutation } from "@tanstack/react-query";
import { isAxiosError } from "axios";

export const useTogglePaymentAcceptedMutation = (
  togglePaymentAcceptedCommandName: string,
  onPaymentAcceptedChange: (
    userPreferencesId: number,
    newPaymentAccepted: boolean,
  ) => void,
) => {
  return useMutation({
    mutationFn: async ({
      id,
      price,
      paymentAccepted,
    }: Pick<UserPreferences, "id" | "price" | "paymentAccepted">) => {
      return await zosiaApi.post<{ msg: string; status: boolean }>(
        zosiaApiRoutes.adminUserPreferencesEdit,
        {
          key: id,
          expected_price: price,
          expected_paid: String(paymentAccepted),
          command: togglePaymentAcceptedCommandName,
        },
        {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        },
      );
    },
    onSuccess: (data, { id }) => {
      onPaymentAcceptedChange(id, data.data.status);
      showCustomToast("success", data.data.msg);
    },
    onError: (error) => {
      showCustomToast(
        "error",
        isAxiosError(error) && error.response?.status === 409
          ? error.response.data.msg
          : "Error while changing payment status.",
      );
      console.error(error);
    },
  });
};

export const useChangeBonusMutation = (
  changeBonusCommandName: string,
  onBonusChange: (userPreferencesId: number, newBonusValue: number) => void,
  onSuccessCallback?: (bonus: number) => void,
  onErrorCallback?: () => void,
) => {
  return useMutation({
    mutationFn: async ({
      userPreferencesId,
      newBonus,
    }: {
      userPreferencesId: number;
      newBonus: number;
    }) => {
      return await zosiaApi.post<{ msg: string; bonus: number }>(
        zosiaApiRoutes.adminUserPreferencesEdit,
        {
          key: userPreferencesId,
          bonus: newBonus,
          command: changeBonusCommandName,
        },
        {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        },
      );
    },
    onSuccess: (data, { userPreferencesId }) => {
      onBonusChange(userPreferencesId, data.data.bonus);
      showCustomToast("success", data.data.msg);

      if (onSuccessCallback) {
        onSuccessCallback(data.data.bonus);
      }
    },
    onError: (error) => {
      showCustomToast("error", "Error while changing bonus.");
      console.error(error);

      if (onErrorCallback) {
        onErrorCallback();
      }
    },
  });
};
