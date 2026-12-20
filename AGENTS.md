提交消息的格式必须是tag: 中文提交消息 / 英文提交消息
如果需要更详细的提交消息可以再使用-m写好更详细的提交消息
tag有fix、feat等，你自己写，到时候方便写版本
下面是示范
```
fix: cherry 参数必须写在软件包前面 / Require cherry flags before the package
```
```
    fix: 原样复制包根文件并限制文件名字段 / Copy root files as-is and restrict filename fields

    store 不再写入 packer/env 字段，只复制包根目录下的文件和 software/；readme、license、recipe 只按 manifest.json 同目
录的字面文件名查找。
    Stop writing packer/env fields, copy only root-level files plus software/, and resolve readme/license/recipe as literal filenames next to manifest.json.
```
每回自动提交前先改版本号，版本号是语义化版本号，先看旧版本号，再看当前改动，然后把旧版本号改成新版本号

版本号变更只针对软件改动，如果软件没改动就不要变更版本号