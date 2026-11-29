const CLOUD = import.meta.env.VITE_CLOUDINARY_CLOUD_NAME;
const PRESET = import.meta.env.VITE_CLOUDINARY_PRESET;

export async function subirImagen(archivo) {
  const form = new FormData();
  form.append('file', archivo);
  form.append('upload_preset', PRESET);
  const respuesta = await fetch(`https://api.cloudinary.com/v1_1/${CLOUD}/image/upload`, {
    method: 'POST',
    body: form,
  });
  const datos = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) throw new Error(datos.error?.message || 'No se pudo subir la imagen.');
  return { url: datos.secure_url, public_id: datos.public_id };
}

// Versión reducida para miniaturas (Cloudinary la genera al vuelo).
export function miniatura(url, ancho = 300, alto = 200) {
  return url.replace('/upload/', `/upload/w_${ancho},h_${alto},c_fill,q_auto,f_auto/`);
}

// Versión grande para la imagen principal (sin recortar).
export function grande(url, ancho = 1200) {
  return url.replace('/upload/', `/upload/w_${ancho},c_limit,q_auto,f_auto/`);
}
