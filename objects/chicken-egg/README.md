# 褐壳鸡蛋

<!-- ASSET-PACK START -->
## 独立资产包

- [在线预览](https://bestyize.github.io/RealWorldBuilder/objects/chicken-egg/asset-preview.html)：直接用 Chrome、Edge 或支持 WebGL 2 的 Safari 打开。默认折叠，画面右侧中部按钮展开管理面板。拖动旋转、滚轮或双指缩放；`#overlay` 隐藏面板按钮。
- [离线 HTML 文件](asset-preview.html)：在 GitHub 点击「Download raw file」，保存后用浏览器打开。
- [Blender 工程](chicken-egg.blend)：编辑源模型。贴图由项目文件管理。
- [游戏模型 GLB](chicken-egg.glb)：正式导入用此文件，模型与贴图在 GLB 内，不需要将预览 HTML 导进游戏。GLB +Y 向上，Blender +Z 向上；鱼头约定 +X。
- [模型预览图](images/cover.webp)：实际模型渲染，非生成概念。

侧卧的褐壳鸡蛋，长 58 毫米，最宽处约 45.6 毫米。GLB 内嵌蛋壳的法线和粗糙度贴图。

预览 HTML 内嵌本资产和运行脚本，不需要起服务、连网、下载 CDN 或加载其他品种。仓库中重建：`node scripts/build-asset-packs.mjs chicken-egg`。
<!-- ASSET-PACK END -->


模型取形于用 ImageGen 生成并修整的[鸡蛋参考图](references/clean-egg.png)。定稿时去掉了表面的褐色斑点，只保留细微的蛋壳纹理。材质用法线和粗糙度表现这层纹理，高光会随光源和视角变化。

参考图没有尺标。模型以长 58 毫米为基准，最大直径约 45.6 毫米，最宽处位于从钝端往窄端约 44% 的位置。根据侧面轮廓还原长轴方向的半径变化，未拍到的环向截面按近圆形推定。

- [窗光预览](https://bestyize.github.io/RealWorldBuilder/objects/chicken-egg/preview.html)展示侧卧在桌上的鸡蛋和左侧窗光下的投影。[离线版](preview.html)可直接用浏览器打开。拖动旋转，使用滚轮或双指缩放，点击「复位」回到参考角度。
- 点击「拆解」或[直接打开展开视图](preview.html#exploded)，拖动滑杆可停在任意开合程度。可分别查看两瓣蛋壳、钝端的壳膜、半透明的生蛋白和蛋黄。点击「合拢」收回所有部件。[查看完整拆解图](images/exploded.webp)。
- [可拆解 GLB](anatomy.glb)和[结构 Blender 工程](anatomy.blend)包含五个可以单独选取的部件。内部按典型生鸡蛋建模，展开时的间距用于观察。
- [GLB 模型](chicken-egg.glb)采用米制、Y 轴向上，包含一枚闭合蛋壳及内嵌贴图。
- [Blender 工程](chicken-egg.blend)保留可编辑的环形网格、细分曲面、打包的贴图、参考相机和摄影棚。
- [同角度对照](comparison.webp)左侧为参考图，右侧为重新导入 GLB 后的渲染。[查看单幅渲染](render.webp)。

## 重建

在仓库根目录运行以下命令。现有贴图已随项目提供。要重建蛋壳纹理，在 Blender 后台运行本目录的 `generate_shell_maps.py`。桌面阴影按鸡蛋的侧卧位置烘焙，结合网格遮光和参考图中可见桌面的亮度。可用安装了 NumPy 和 OpenCV 的 Python 运行本目录的 `bake_tabletop.py` 重建桌面光照图。

```sh
blender -b --factory-startup --python-exit-code 1 -P objects/chicken-egg/create_model.py
blender -b --factory-startup --python-exit-code 1 -P objects/chicken-egg/create_anatomy.py
npm run build
```
