import http from "@/api"
import { Login } from "@/api/interface/index"
import authMenuList from "@/assets/json/authMenuList.json"

/** 后端用户信息体 按钮权限挂在 buttons 上 */
interface UserInfoVO {
  username: string
  nickname: string
  role: string
  buttons: Login.ResAuthButtons
}

/** 登录 FastAPI 后端 口令由登录页先做 md5 后端同时兼容明文与摘要 */
export const loginApi = (params: Login.ReqLoginForm) => http.post<Login.ResLogin>("/login", params)

/**
 * @description 获取按钮权限
 */
export const getAuthButtonListApi = async () => {
  const res = await http.get<UserInfoVO>("/user/info", undefined, { loading: false, cancel: false })
  return { ...res, data: res.data?.buttons ?? {} }
}

/**
 * @description 获取菜单列表（前端路由配置，不经后端）
 */
export const getAuthMenuListApi = () => {
  return Promise.resolve({ code: 200, data: authMenuList.data as Menu.MenuOptions[], msg: "成功" })
}

/**
 * @description 用户退出登录
 */
export const logoutApi = () => http.post<{ logoutAt: string }>("/login/outLogin", undefined, { loading: false })
