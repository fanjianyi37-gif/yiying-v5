import {
  Callout,
  Card,
  CardBody,
  CardHeader,
  Divider,
  Grid,
  H1,
  H2,
  Stack,
  Text,
} from "cursor/canvas";

export default function YiyingWhatItBecomes() {
  return (
    <Stack gap={20}>
      <Stack gap={8}>
        <H1>衣映改完后，打开会是什么样</H1>
        <Text tone="secondary">
          给卖衣服的老板用。目标只有一件事：今晚做出一条自己看过、敢下载去发的片子。
        </Text>
      </Stack>

      <Callout tone="info" title="一句话">
        打开软件，先选今天拍哪件衣服。把手机视频放进去。软件告诉你能讲什么、还缺什么。你看完一条片子，下载到电脑，自己去抖音或小红书发。
      </Callout>

      <H2>打开后的三个画面</H2>
      <Grid columns={3} gap={12}>
        <Card>
          <CardHeader>画面 1 · 今天拍哪件</CardHeader>
          <CardBody>
            <Stack gap={6}>
              <Text>中间是店里衣服的名字，比如「雾蓝衬衫」。</Text>
              <Text>下面一个大按钮：开始做一条。</Text>
              <Text>旁边是以前做过的片子。</Text>
            </Stack>
          </CardBody>
        </Card>
        <Card>
          <CardHeader>画面 2 · 做到哪了</CardHeader>
          <CardBody>
            <Stack gap={6}>
              <Text>这件衣服的图。</Text>
              <Text>顾客在问什么。</Text>
              <Text>视频进来了几段。</Text>
              <Text>还缺哪一段。</Text>
              <Text>只有一个下一步按钮。</Text>
            </Stack>
          </CardBody>
        </Card>
        <Card>
          <CardHeader>画面 3 · 看片下载</CardHeader>
          <CardBody>
            <Stack gap={6}>
              <Text>竖屏成片，能播放。</Text>
              <Text>下面是要说的话和发布文案。</Text>
              <Text>看完才能点下载。</Text>
              <Text>下载后自己去平台发。</Text>
            </Stack>
          </CardBody>
        </Card>
      </Grid>

      <H2>做一条片子，你会经过的步骤</H2>
      <Stack gap={8}>
        <Text>1. 选衣服：雾蓝衬衫。没有款号也可以先做。</Text>
        <Text>2. 写下顾客的问题：抬手会不会紧。</Text>
        <Text>3. 把手机里的视频放进电脑。</Text>
        <Text>4. 软件告诉你：这段能用，这段不是这件，这段抬手没拍全。</Text>
        <Text>5. 先给你看一条要说的话。没有依据的句子空着。</Text>
        <Text>6. 如果缺画面，给你一张拍摄单：拍哪里、拍几秒。</Text>
        <Text>7. 片子做好后，你从头看到尾。</Text>
        <Text>8. 下载成片、字幕和发布文案。</Text>
      </Stack>

      <Divider />

      <H2>最后你手里有什么</H2>
      <Grid columns={2} gap={12}>
        <Card>
          <CardHeader>能拿走的东西</CardHeader>
          <CardBody>
            <Stack gap={6}>
              <Text>一条竖屏短视频。</Text>
              <Text>一份字幕。</Text>
              <Text>一段可复制的发布文案。</Text>
              <Text>一张封面图。</Text>
            </Stack>
          </CardBody>
        </Card>
        <Card>
          <CardHeader>软件不会替你做的</CardHeader>
          <CardBody>
            <Stack gap={6}>
              <Text>不会自动发到抖音或小红书。</Text>
              <Text>不会在没拍到时编造「不紧」「很透」。</Text>
              <Text>不会把演示衣服当成店里的货。</Text>
            </Stack>
          </CardBody>
        </Card>
      </Grid>
    </Stack>
  );
}
