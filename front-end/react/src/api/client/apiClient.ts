import { httpClient } from "./httpClient";
import type { ApiSuccessEnvelope } from "../types";
import type { AxiosRequestConfig } from "axios";
type QueryParams = Record<string, string | number | boolean | undefined>;
type RequestOptions = Pick<AxiosRequestConfig, "headers">;
class ApiClient {
  async get<T>(url: string, params?: QueryParams) {
    const response = params ? await httpClient.get<ApiSuccessEnvelope<T>>(url, { params }) : await httpClient.get<ApiSuccessEnvelope<T>>(url);
    return response.data.data;
  }
  async post<T>(url: string, data?: unknown, options?: RequestOptions) {
    const response = options ? await httpClient.post<ApiSuccessEnvelope<T>>(url, data, options) : await httpClient.post<ApiSuccessEnvelope<T>>(url, data);
    return response.data.data;
  }
  async put<T>(url: string, data?: unknown, options?: RequestOptions) {
    const response = options ? await httpClient.put<ApiSuccessEnvelope<T>>(url, data, options) : await httpClient.put<ApiSuccessEnvelope<T>>(url, data);
    return response.data.data;
  }
  async patch<T>(url: string, data?: unknown, options?: RequestOptions) {
    const response = options ? await httpClient.patch<ApiSuccessEnvelope<T>>(url, data, options) : await httpClient.patch<ApiSuccessEnvelope<T>>(url, data);
    return response.data.data;
  }
  async delete<T>(url: string, options?: RequestOptions) {
    const response = options ? await httpClient.delete<ApiSuccessEnvelope<T>>(url, options) : await httpClient.delete<ApiSuccessEnvelope<T>>(url);
    return response.data.data;
  }
}
export const apiClient = new ApiClient();
