from typing import Any, Generator
from dify_plugin.entities.tool import ToolInvokeMessage
from dify_plugin import Tool
import uuid
import requests
import hashlib
import base64

def is_valid_uuid(uuid_str: str) -> bool:
    try:
        uuid.UUID(uuid_str)
        return True
    except Exception:
        return False


class WecomGroupBotTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        """
        invoke tools
        """

        content = tool_parameters.get("content", "")
        file = tool_parameters.get("file")

        if not content:
            yield self.create_text_message("Invalid parameter content")
        hook_key = tool_parameters.get("hook_key", "")



        if not is_valid_uuid(hook_key):
            yield self.create_text_message(f"Invalid parameter hook_key ${hook_key}, not a valid UUID")
        message_type = tool_parameters.get("message_type", "text")
        if message_type == "markdown":
            payload = {"msgtype": "markdown", "markdown": {"content": content}}
        elif  message_type == "markdown_v2":
            payload = {"msgtype": "markdown_v2", "markdown_v2": {"content": content}}
        elif message_type == "file":
            file_url = tool_parameters.get("file_url", "")

            if file_url[-1] == '/':
                file_url = file_url[:-1]
            # 处理文件类型消息 - 直接从网络下载并上传
            if not file:
                yield self.create_text_message("File parameter is required for file message type")
            if file_size > 1024 * 1024 * 20:  # 20MB
                yield self.create_text_message("Failed to send the png message, the file size cannot exceed 2MB")

            file_path = file.url
            file_name = file.filename
            
            # 从网络下载文件内容
            try:
                response = requests.get(file_url + file_path, stream=True)
                if response.status_code == 200:
                    # 直接上传文件内容，不保存到本地
                    upload_result = self.upload_media_from_memory(
                        file_content=response.content,
                        filename=file_name,
                        hook_key=hook_key
                    )
                    
                    if 'media_id' in upload_result:
                        payload = {
                            "msgtype": "file",
                            "file": {
                                "media_id": upload_result['media_id']
                            }
                        }
                    else:
                        yield self.create_text_message(f"Failed to upload file: {upload_result}")
                else:
                    yield self.create_text_message(f"Failed to download file, status code: {response.status_code}")
            
            except Exception as e:
                yield self.create_text_message(f"Failed to process file: {e}")
                return

        elif  message_type == "png":
            file_path = file.url
            file_size = file.size
            file_url = tool_parameters.get("file_url", "")

            if file_url[-1] == '/':
                file_url = file_url[:-1]
            if file_size > 1024 * 1024 * 2:  # 2MB
                yield self.create_text_message("Failed to send the png message, the file size cannot exceed 2MB")

            response = requests.get(file_url + + file_path, stream=True)
            
            if response.status_code == 200:
                md5_hash = hashlib.md5()
                file_content = b''  
                
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        md5_hash.update(chunk)
                        file_content += chunk 
                
                image_md5 = md5_hash.hexdigest()
                image_base64 = str(base64.b64encode(file_content), encoding='utf-8')

            payload = {
              "msgtype": "image",
              "image": {
                 "base64": image_base64,
                 "md5": image_md5
              }
           }
        else:
            payload = {"msgtype": "text", "text": {"content": content}}
        api_url = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send"
        headers = {"Content-Type": "application/json"}
        params = {"key": hook_key}
        try:
            res = requests.post(api_url, headers=headers, params=params, json=payload)
            if res.is_success:
                yield self.create_text_message("Text message sent successfully")
            else:
                yield self.create_text_message(
                    f"Failed to send the text message, status code: {res.status_code}, response: {res.text}"
                )
        except Exception as e:
            yield self.create_text_message("Failed to send message to group chat bot. {}".format(e))

    def upload_media_from_memory(self, file_content: bytes, filename: str, hook_key: str) -> dict:
            """
            直接从内存上传文件到企业微信
            """
            upload_url = f"https://qyapi.weixin.qq.com/cgi-bin/webhook/upload_media"
            params = {
                "key": hook_key,
                "type": "file"
            }
            
            # 使用BytesIO创建文件对象
            from io import BytesIO
            file_obj = BytesIO(file_content)
            
            files = {
                'media': (filename, file_obj, 'application/octet-stream')
            }
            
            try:
                response = requests.post(upload_url, params=params, files=files)
                return response.json()
            except Exception as e:
                return {"errcode": -1, "errmsg": str(e)}
            finally:
                file_obj.close()

    def media(self, media_id, hook_key: str):
        """
        发送媒体文件消息
        """
        api_url = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send"
        params = {"key": hook_key}
        data = {
            "msgtype": "file",
            "file": {
                "media_id": media_id
            }
        }
        return requests.post(api_url, params=params, json=data).json()