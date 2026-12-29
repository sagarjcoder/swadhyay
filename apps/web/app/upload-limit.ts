export const uploadMiB = Number(process.env.NEXT_PUBLIC_UPLOAD_MIB || 10);
export const uploadBytes = uploadMiB * 1024 * 1024;
