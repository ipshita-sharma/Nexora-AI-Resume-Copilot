import { request } from "@/services/api";

export async function askAssistant(
  message: string,
  resumeText: string = "",
  token?: string | null
) {
  return request<{ response: string }>("/assistant", {
      method: "POST",
      body: JSON.stringify({
        message,
        resume_text: resumeText
      })
  }, token);
}
