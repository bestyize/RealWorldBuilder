# 雷龙鱼

[打开离线预览](preview.html) 可拖动旋转、滚轮或双指缩放。点「正面」可同时看到两片胸鳍，也可切换侧视、斜侧和俯视，或播放三秒循环的原地游动。模型、贴图和 Three.js 已嵌入页面。

- [Blender 工程](snakehead.blend) 包含鱼体、五片独立的鳍、眼睛、管状鼻孔、口裂、十根骨骼和配准相机。贴图已打包，可直接编辑。
- [GLB 模型](snakehead.glb) 包含同一套网格、材质、蒙皮和游动动画。鱼头朝 +X，Blender 工程中 +Z 向上，GLB 中 +Y 向上。
- [照片与模型对照](comparison.webp) 的两幅图采用相同朝向和比例。下图取自浏览器中的实际 GLB。
- [胸鳍修改前后](pectoral-comparison.webp) 使用同一正面相机和静止帧，可对照两侧鳍根和鳍尖的高度。

## 还原依据

[原始截图](references/original.jpg) 保存了用户提供的完整画面。[侧视底图](references/side.jpg) 将截图逆时针旋转 90°，再裁出完整鱼身。眼位、吻线、鳃盖、背鳍和臀鳍的起止、尾柄及尾鳍扇缘均按这张照片定位。可见侧的黑色鳞斑、后半身的金黄斑块和鳍膜条纹取自原照。胸鳍下方遮住的鳞纹从相邻体侧补绘。

两侧胸鳍沿鱼身中线镜像。鳍根、扇面、条纹和展开角度均取自原照中完整可见的近侧胸鳍，游动时左右同步抬落。

头宽、背腹面和另一侧体纹按单张侧照推定。[俯视造型参考](references/top-study.png) 由内置 ImageGen 根据原照生成，用于估计横截面和补绘背部中线。[生成提示词](references/top-study-prompt.txt) 随工程保留。照片缺少尺标，吻端至尾尖约为 1 个相对单位。

## 重新构建

在仓库根目录运行。重新烘焙贴图使用含 NumPy、Pillow、SciPy 和 OpenCV 的 Python 环境。已有贴图和轮廓数据可以直接用于 Blender 建模步骤。

```sh
python3 fish/snakehead/bake_maps.py
blender -b --factory-startup --python-exit-code 1 -P fish/snakehead/build_model.py
npm run build
```

Blender 中的正交相机与侧视底图配准。在相机数据中启用背景图，可叠加原照核对轮廓。动作以每秒 24 帧播放，第 1 帧和第 73 帧为相同的中性姿态。

## 验证

将 GLB 导回空白 Blender 场景后，12 个鱼体网格在中性姿态、四分之一游动周期和循环接缝处的整体尺寸均与源工程一致。离线网页内嵌的 GLB 与独立文件逐字节一致。桌面横屏和手机竖屏尺寸均已打开检查，并实测了视角切换、拖动、缩放、播放和暂停。

在 Blender 工程与重新导入的 GLB 中，分别逐帧核对了两片胸鳍对应点的高度，覆盖完整游动循环。
