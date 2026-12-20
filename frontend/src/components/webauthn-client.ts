import { request } from "./academic-transport";

type Options = Omit<PublicKeyCredentialRequestOptions, "challenge" | "allowCredentials"> & {
  challenge: string;
  allowCredentials?: Array<Omit<PublicKeyCredentialDescriptor, "id"> & { id: string }>;
};

function decode(value: string): ArrayBuffer {
  const raw = atob(value.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - value.length % 4) % 4));
  return Uint8Array.from(raw, (char) => char.charCodeAt(0)).buffer as ArrayBuffer;
}

function encode(value: ArrayBuffer): string {
  let raw = "";
  for (const byte of new Uint8Array(value)) raw += String.fromCharCode(byte);
  return btoa(raw).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

export async function verifyPasskey(): Promise<void> {
  if (!window.PublicKeyCredential || !navigator.credentials) throw new Error("Passkeys are unavailable in this browser.");
  const { challenge_id, options } = await request<{ challenge_id: string; options: Options }>(
    "/api/v1/auth/step-up/webauthn/options", {});
  const credential = await navigator.credentials.get({ publicKey: {
    ...options,
    challenge: decode(options.challenge),
    allowCredentials: options.allowCredentials?.map((item) => ({ ...item, id: decode(item.id) })),
  } }) as PublicKeyCredential | null;
  if (!credential) throw new Error("Passkey verification was cancelled.");
  const response = credential.response as AuthenticatorAssertionResponse;
  await request("/api/v1/auth/step-up/webauthn/verify", {
    challenge_id,
    credential: {
      id: credential.id, rawId: encode(credential.rawId), type: credential.type,
      response: {
        authenticatorData: encode(response.authenticatorData),
        clientDataJSON: encode(response.clientDataJSON),
        signature: encode(response.signature),
        userHandle: response.userHandle ? encode(response.userHandle) : null,
      },
      clientExtensionResults: credential.getClientExtensionResults(),
    },
  });
}
