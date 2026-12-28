"use client";

import { useTranslations } from "next-intl";
import { Dialog } from "./dialog";
import { Form } from "./form";

type ConfirmProps = {
  title: string;
  text: string;
  confirm: string;
  onClose: () => void;
  onConfirm: () => Promise<void>;
};

export function ConfirmDialog({ title, text, confirm, onClose, onConfirm }: ConfirmProps) {
  const t = useTranslations("Common");
  return (
    <Dialog title={title} onClose={onClose}>
      <Form
        submit={confirm}
        onSubmit={onConfirm}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("cancel")}
          </button>
        }
      >
        <p>{text}</p>
      </Form>
    </Dialog>
  );
}
