import axios, { AxiosError, AxiosInstance, AxiosRequestConfig, AxiosResponse, InternalAxiosRequestConfig } from "axios"
import { ElMessage } from "element-plus"

import { ResultData } from "@/api/interface"
import { showFullScreenLoading, tryHideFullScreenLoading } from "@/components/Loading/fullScreen"
import { LOGIN_URL } from "@/config"
import { ResultEnum } from "@/enums/httpEnum"
import router from "@/routers"
import { useUserStore } from "@/stores/modules/user"

import { AxiosCanceler } from "./helper/axiosCancel"
import { checkStatus } from "./helper/checkStatus"

export interface CustomAxiosRequestConfig extends InternalAxiosRequestConfig {
  loading?: boolean
  cancel?: boolean
}

/** 模板约定成功码 200 后端 FastAPI 约定成功码 0 两者都放行 */
const SUCCESS_CODES: (number | string)[] = [ResultEnum.SUCCESS, 0]
/** 登录失效 模板 401 与后端 40100 都要跳回登录页 */
const OVERDUE_CODES: (number | string)[] = [ResultEnum.OVERDUE, 40100]

/** 后端返回体是 code data message description 前端模板读 msg 这里统一兜底 */
const errorText = (body: any): string => body?.msg || body?.message || body?.description || "请求失败"

const hasCode = (body: any): boolean => body !== null && body !== undefined && body.code !== undefined && body.code !== null

const codeIn = (codes: (number | string)[], code: number | string): boolean => codes.some(item => `${item}` === `${code}`)

/** 请求被主动取消时不需要弹任何提示 */
const isCanceled = (error: any): boolean => axios.isCancel(error) || error?.code === "ERR_CANCELED"

/** 请求可选配置 只关心 loading 与 cancel 其余原样透传给 axios */
export interface RequestOptions {
  loading?: boolean
  cancel?: boolean
  params?: Record<string, any>
  [key: string]: any
}

const config = {
  // 默认地址请求地址，可在 .env.** 文件中修改
  baseURL: import.meta.env.VITE_API_URL as string,
  // 设置超时时间
  timeout: ResultEnum.TIMEOUT as number,
  // 跨域时候允许携带凭证
  withCredentials: true
}

const axiosCanceler = new AxiosCanceler()

class RequestHttp {

  service: AxiosInstance

  public constructor(config: AxiosRequestConfig) {
    // instantiation
    this.service = axios.create(config)

    /**
     * @description 请求拦截器
     * 只负责令牌与取消登记 全屏 loading 交给 dispatch 的 finally 释放
     */
    this.service.interceptors.request.use(
      (config: CustomAxiosRequestConfig) => {
        const userStore = useUserStore()
        // 重复请求不需要取消，在 api 服务中通过指定的第三个参数: { cancel: false } 来控制
        config.cancel ??= true
        if (config.cancel) axiosCanceler.addPending(config)
        if (config.headers && typeof config.headers.set === "function") {
          const token = userStore.token || ""
          config.headers.set("x-access-token", token)
          config.headers.set("Authorization", `Bearer ${token}`)
        }
        return config
      },
      (error: AxiosError) => {
        return Promise.reject(error)
      }
    )

    /**
     * @description 响应拦截器
     * 服务器返回信息 -> 统一处理业务码 -> 客户端拿到 data
     */
    this.service.interceptors.response.use(
      (response: AxiosResponse & { config: CustomAxiosRequestConfig }) => {
        const { data, config } = response

        const userStore = useUserStore()
        axiosCanceler.removePending(config)
        // 登录失效
        if (hasCode(data) && codeIn(OVERDUE_CODES, data.code)) {
          userStore.setToken("")
          router.replace(LOGIN_URL)
          ElMessage.error(errorText(data))
          return Promise.reject(data)
        }
        // 全局错误信息拦截（防止下载文件的时候返回数据流，没有 code 直接报错）
        if (hasCode(data) && !codeIn(SUCCESS_CODES, data.code)) {
          ElMessage.error(errorText(data))
          return Promise.reject(data)
        }
        // 成功请求（在页面上除非特殊情况，否则不用处理失败逻辑）
        return data
      },
      async (error: AxiosError) => {
        const { response, config } = error
        axiosCanceler.removePending(config as CustomAxiosRequestConfig)
        // 取消请求是预期行为 静默返回
        if (isCanceled(error)) return Promise.reject(error)
        // 请求超时 && 网络错误单独判断，没有 response
        if (error.message.indexOf("timeout") !== -1) ElMessage.error("请求超时！请您稍后重试")
        if (error.message.indexOf("Network Error") !== -1) ElMessage.error("网络错误！请您稍后重试")
        // 根据服务器响应的错误状态码，做不同的处理
        if (response) checkStatus(response.status)
        // 服务器结果都没有返回(可能服务器错误可能客户端断网)，断网处理:可以跳转到断网页面
        if (!window.navigator.onLine) router.replace("/500")
        return Promise.reject(error)
      }
    )
  }

  /**
   * @description 统一派发 全屏 loading 在 finally 释放
   * 请求成功 失败 被取消 拦截器抛错 四种情况都只释放一次 不会漏也不会重复扣减
   */
  private async dispatch<T>(runner: () => Promise<any>, withLoading: boolean): Promise<T> {
    if (withLoading) showFullScreenLoading()
    try {
      return (await runner()) as T
    } finally {
      if (withLoading) tryHideFullScreenLoading()
    }
  }

  /**
   * @description 常用请求方法封装
   */
  get<T>(url: string, params?: object, _object: RequestOptions = {}): Promise<ResultData<T>> {
    const withLoading = _object.loading ?? true
    return this.dispatch<ResultData<T>>(() => this.service.get(url, { params, ..._object }), withLoading)
  }

  post<T>(url: string, params?: object | string, _object: RequestOptions = {}): Promise<ResultData<T>> {
    const withLoading = _object.loading ?? true
    return this.dispatch<ResultData<T>>(() => this.service.post(url, params, _object), withLoading)
  }

  put<T>(url: string, params?: object, _object: RequestOptions = {}): Promise<ResultData<T>> {
    const withLoading = _object.loading ?? true
    return this.dispatch<ResultData<T>>(() => this.service.put(url, params, _object), withLoading)
  }

  patch<T>(url: string, params?: object, _object: RequestOptions = {}): Promise<ResultData<T>> {
    const withLoading = _object.loading ?? true
    return this.dispatch<ResultData<T>>(() => this.service.patch(url, params, _object), withLoading)
  }

  delete<T>(url: string, params?: any, _object: RequestOptions = {}): Promise<ResultData<T>> {
    const withLoading = _object.loading ?? true
    return this.dispatch<ResultData<T>>(() => this.service.delete(url, { params, ..._object }), withLoading)
  }

  download(url: string, params?: object, _object: RequestOptions = {}): Promise<BlobPart> {
    const withLoading = _object.loading ?? true
    return this.dispatch<BlobPart>(
      () => this.service.post(url, params, { ..._object, responseType: "blob" }),
      withLoading
    )
  }
}

export default new RequestHttp(config)
