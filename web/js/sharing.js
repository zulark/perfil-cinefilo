import { HEIGHT, WIDTH, surface } from "./canvas/toolkit.js";
import { BRAND } from "./brand.js";

const IN_APP_BROWSER = /Instagram|FBAN|FBAV|Line\/|TikTok|musical_ly|Twitter/i;

export const isInAppBrowser = () => IN_APP_BROWSER.test(navigator.userAgent);

export async function imageFile(stage, profile, id) {
  const canvas = surface(WIDTH, HEIGHT);
  stage.renderStill(canvas.getContext("2d"));
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  return new File([blob], `${BRAND.toLowerCase()}-${profile.username}-${id}.png`, { type: "image/png" });
}

export const canShareFiles = () => {
  const probe = new File([new Blob(["x"], { type: "image/png" })], "x.png", { type: "image/png" });
  return Boolean(navigator.canShare?.({ files: [probe] }));
};

// Devolve false quando a pessoa fecha a janela do sistema sem escolher ninguém
export async function shareImage(file, text) {
  try {
    await navigator.share({ files: [file], text });
    return true;
  } catch (error) {
    if (error.name === "AbortError") return false;
    throw error;
  }
}

export function saveFile(file) {
  const address = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = address;
  link.download = file.name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(address), 10000);
}

export const profileLink = (profile) => `${location.origin}/?u=${encodeURIComponent(profile.username)}`;
