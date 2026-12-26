import {
  Callout,
  Card,
  CardBody,
  CardHeader,
  Divider,
  Grid,
  H1,
  H2,
  Pill,
  Row,
  Stack,
  Stat,
  Table,
  Text,
  useState,
} from "cursor/canvas";

type Tab = "judge" | "core" | "why" | "publish" | "second" | "human";

const TABS: { id: Tab; label: string }[] = [
  { id: "judge", label: "总判断" },
  { id: "core", label: "核心流程" },
  { id: "why", label: "为什么买" },
  { id: "publish", label: "下载和分发" },
  { id: "second", label: "第二功能" },
  { id: "human", label: "数字人副功能" },
];

export default function YiyingDigitalHumanAdvice() {
  const [tab, setTab] = useState<Tab>("judge");

  return (
    <Stack gap={20}>
      <Stack gap={8}>
        <H1>三块功能，衣映该怎么收</H1>
        <Text tone="secondary">
          针对这一版：核心出片流程、铺量分发和素材库、数字人副功能。第一批用户仍是卖衣服的老板。
        </Text>
      </Stack>

      <Row gap={8} wrap>
        {TABS.map((item) => (
          <Pill
            key={item.id}
            active={tab === item.id}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </Pill>
        ))}
      </Row>

      {tab === "judge" && (
        <Stack gap={16}>
          <Callout tone="warning" title="总判断">
            第一块可以做，而且应该做成产品本身。第二块现在不能做进产品。第三块如果一定要留，只能当副功能，并且数字人不能穿这件待售衣服去卖货。
          </Callout>
          <Grid columns={3} gap={12}>
            <Stat value="做" label="实拍指导、分析、出片" tone="success" />
            <Stat value="先不做" label="铺量、代发、素材商城" tone="danger" />
            <Stat value="可留副线" label="数字人只讲解" tone="warning" />
          </Grid>
          <Text>
            店主打开软件，要能今晚做出一条自己看过、敢下载去发的片子。三块功能如果同时铺开，首页会变成选模式，主路会被冲掉。
          </Text>
        </Stack>
      )}

      {tab === "core" && (
        <Stack gap={16}>
          <Text>
            你写的六步，前五步方向对。第六步里「直接分发到各个平台」现在做不到稳妥交付。
          </Text>
          <Table
            headers={["你写的步骤", "可以怎么做", "要改的地方"]}
            rows={[
              [
                "打开软件，选今天要卖的衣服",
                "首页只做这件事",
                "不要先让店主选模式",
              ],
              [
                "判断这件衣服拍成什么样好卖，并指导拍什么",
                "按品类给出拍摄清单：平铺、特写、吊牌、上身、尺码",
                "软件能判断缺什么、哪种拍法更清楚。它判断不了这条一定会卖爆",
              ],
              [
                "导入后认出片段，指出能说明什么、还缺什么",
                "这是核心能力，衣映第四版已经在往这边做",
                "认错了要允许店主改标签",
              ],
              [
                "按「用户为什么买」生成短片",
                "先定这件衣服的购买理由，再决定这条片子证明哪一句",
                "一条 20 秒片子仍只证明一个理由，不要五个理由全塞进去",
              ],
              [
                "字幕、配乐、旁白，核对画面，缺镜就补拍",
                "保留。没有依据的句子留空",
                "配乐只能用已授权或店主自己的音乐",
              ],
              [
                "预览、下载，也可以直接分发",
                "预览和下载做进第一版",
                "分发先做成发布准备包：成片、封面、文案、声明提醒。店主自己去平台发",
              ],
            ]}
            rowTone={["success", "warning", "success", "warning", "success", "warning"]}
          />
        </Stack>
      )}

      {tab === "why" && (
        <Stack gap={16}>
          <Callout tone="info" title="「为什么买」可以当总纲，不能当一条片子的全部内容">
            顾客买衣服，心里通常就几件事：适不适合我、穿不穿得上、料子值不值、买错怎么办、为什么现在买。产品应该先帮店主看清这件衣服靠哪一件成交，再让每一条片子把其中一件证明清楚。
          </Callout>
          <Table
            headers={["层级", "软件做什么", "例子"]}
            rows={[
              [
                "这件衣服为什么有人买",
                "根据品类、价格、面料、版型，列出 2 到 3 个最可能的购买理由",
                "这条阔腿裤，主要靠遮胯和能坐下",
              ],
              [
                "今天先拍哪一条",
                "选出当前素材够证明的那一个理由",
                "今天先拍「坐下会不会绷」",
              ],
              [
                "这条片子怎么排",
                "开头抛出这个理由，中间用实拍证明，结尾给选码或到店动作",
                "先看坐下，再看腰头，最后对照尺码表",
              ],
            ]}
          />
          <Text>
            你上次贴过的材料也写了：一条视频只主打一个顾虑，五个全塞进去，完播会掉。所以「为什么买」用来决定拍什么、先拍哪条；单条成片仍然只证明一件事。
          </Text>
        </Stack>
      )}

      {tab === "publish" && (
        <Stack gap={16}>
          <Text>
            下载到电脑，第一版就能做。直接分发到各个平台，卡在平台权限，不卡在剪辑。
          </Text>
          <Table
            headers={["平台", "这次核对到的官方情况", "衣映现在能交付什么"]}
            rows={[
              [
                "抖音",
                "开放平台有「代替用户发布内容」能力，但当前说明写的是仅支持网站应用，且准入主体为党政机关或事业单位，不可面向普通用户。代运营代发视频能力已于 2024 年 10 月下线",
                "导出成片、封面、文案，店主自己发",
              ],
              [
                "小红书",
                "开放平台文档 2026-12-14 显示，目前公开可申请的只有用户基本信息。发布笔记仍是内测，需人工审核，仅特定场景开放",
                "同样只做发布准备包",
              ],
              [
                "视频号",
                "视频号助手公开 API 列表覆盖直播、橱窗、留资、数据，未见公开发布视频接口。微信开放社区也曾答复没有发布视频的接口",
                "同样只做发布准备包",
              ],
            ]}
            rowTone={["warning", "warning", "warning"]}
          />
          <Callout tone="warning" title="不要用浏览器脚本去代发">
            没有官方权限时，用脚本登录店主账号自动点发布，账号风险在店主身上。衣映第四版现在也是下载后由本人发布。第一版继续这条路。
          </Callout>
        </Stack>
      )}

      {tab === "second" && (
        <Stack gap={16}>
          <Text>
            第二块看起来像完整产品，其实是另一门生意：矩阵运营、分销撮合、素材版权。店主今晚出片用不到这些。
          </Text>
          <Table
            headers={["你想做的", "为什么现在不能做进产品"]}
            rows={[
              [
                "多账号铺量",
                "抖音把多账号发布高度相似内容、用 AI 批量生产低质内容，写进了同质化违规。10 月公告也处置过人物、脚本、商品高度相似的带货视频",
              ],
              [
                "达人分销",
                "这是撮合生意，要货盘、佣金、结算和售后。店主工作台先解决自己的片子",
              ],
              [
                "自动代发",
                "见上一页。没有稳定官方权限，就不能写成产品功能",
              ],
              [
                "音色商城、风格包、动效库",
                "网上能看到，不等于能拆进另一个软件再卖。剪映素材协议写明，素材在剪映内使用，不能单独下载后拿到别的平台编辑分发。衣映若做库，只能用自制、已获授权、或店主自己上传的",
              ],
            ]}
            rowTone={["danger", "danger", "danger", "danger"]}
          />
        </Stack>
      )}

      {tab === "human" && (
        <Stack gap={16}>
          <Callout tone="warning" title="数字人可以留，但不能按「现在很火」来定义">
            店家想要，说明他们缺出镜、缺讲解。副功能可以回应这个需求。数字人穿上待售衣服去展示上身，仍然不行。标明 AI，也不能把生成上身变成合格的商品展示。
          </Callout>
          <Grid columns={2} gap={12}>
            <Card>
              <CardHeader>副功能可以做</CardHeader>
              <CardBody>
                <Stack gap={6}>
                  <Text>数字人出镜讲解，身上不穿这件待售衣服。</Text>
                  <Text>只说已经核对过的成分、尺码、售后。</Text>
                  <Text>讲完切到这件衣服的实拍。</Text>
                  <Text>成片标明内容由 AI 生成，并提醒发布时声明。</Text>
                </Stack>
              </CardBody>
            </Card>
            <Card>
              <CardHeader>副功能不要做</CardHeader>
              <CardBody>
                <Stack gap={6}>
                  <Text>生成模特穿上这件衣服走秀、抬手、转身。</Text>
                  <Text>三种生成身材，配上试穿码。</Text>
                  <Text>用生成特写代替这件衣服的近景。</Text>
                  <Text>默认打开数字人，让没拍视频的店主直接出片。</Text>
                </Stack>
              </CardBody>
            </Card>
          </Grid>
          <Text>
            入口放在成片之后：实拍已经够了，店主不想自己出镜，再选「用数字人讲解」。没有实拍，数字人这条路走不通。这样它是副功能，不会变成第二条卖货主路。
          </Text>
        </Stack>
      )}

      <Divider />
      <Text tone="tertiary" size="small">
        依据 2026-12-26 核对：抖音开放平台代发能力说明与 2024-10 下线通知、小红书开放平台 Scope 文档、视频号助手 API 列表、剪映素材许可协议、衣映第四版发布流程。抖音能力页本次打开超时，准入条件来自此前检索到的官方页面摘录，上线前应再打开原文确认。
      </Text>
    </Stack>
  );
}
