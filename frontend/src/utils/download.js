import api from '../services/api';

export async function downloadProtectedFile(apiPath, fallbackFilename = 'report.pdf') {
  const response = await api.get(apiPath, { responseType: 'blob' });
  const blobUrl = window.URL.createObjectURL(response.data);
  const link = document.createElement('a');
  link.href = blobUrl;
  link.download = fallbackFilename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => window.URL.revokeObjectURL(blobUrl), 1000);
}
