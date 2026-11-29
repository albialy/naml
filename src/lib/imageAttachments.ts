export const maxImageBytes = 3 * 1024 * 1024;

export function imageDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => typeof reader.result === "string" ? resolve(reader.result) : reject(new Error("صورة غير صالحة"));
    reader.onerror = () => reject(new Error("تعذرت قراءة الصورة"));
    reader.readAsDataURL(blob);
  });
}
